import base64
from types import SimpleNamespace

import pytest
from PIL import Image

from postal import imagen, prompts
from postal.ajustes import AJUSTES_POR_DEFECTO, Rutas, cargar_ajustes, estimar_coste, precio_imagen
from postal.motores import ErrorMotor, ErrorPresupuesto, MotorGemini, MotorSimulado, Peticion

MODELO = "gemini-nano-banana-2.1"


def preparar(tmp_path, **cambios):
    rutas = Rutas(tmp_path)
    rutas.crear()
    ajustes = cargar_ajustes(rutas)
    ajustes.update({"latencia_simulada": 0, **cambios})
    return rutas, ajustes


def peticion(variante=0):
    return Peticion(
        tarea="cara",
        prompt="prueba",
        imagenes=[Image.new("RGB", (1024, 1024), (90, 90, 90)), Image.new("RGB", (600, 800), (200, 150, 120))],
        modelo=MODELO,
        tamano="1K",
        aspecto="1:1",
        variante=variante,
        pistas={"caja_cabeza": [400, 380, 620, 650]},
    )


def test_precios_cuadran_con_la_tabla_oficial():
    assert precio_imagen(MODELO, "1K") == pytest.approx(0.0336)
    assert precio_imagen(MODELO, "4K") == pytest.approx(0.1134)
    assert precio_imagen("gemini-3-pro-image", "2K") == pytest.approx(0.1344)


def test_prompt_cara_explica_cada_referencia():
    texto = prompts.prompt_cara(dict(AJUSTES_POR_DEFECTO), "lleva gafas", con_avatar=True, n_fotos=2)
    assert "image 2 is their character design" in texto
    assert "images 3 to 4 are real photos" in texto
    assert "lleva gafas" in texto and "{" not in texto


def test_simulado_usa_la_cache_y_apunta_lo_que_habria_costado(tmp_path):
    rutas, ajustes = preparar(tmp_path)
    motor = MotorSimulado(rutas, ajustes)
    primera = motor.generar(peticion())
    segunda = motor.generar(peticion())
    assert primera.imagen.size == (1024, 1024)
    assert not primera.desde_cache and segunda.desde_cache and segunda.coste == 0
    totales = motor.libro.totales()
    assert totales["llamadas_simuladas"] == 1 and totales["real"] == 0
    assert totales["simulado"] == pytest.approx(estimar_coste(MODELO, "1K", 2), abs=1e-4)


def test_variantes_distintas_no_comparten_cache(tmp_path):
    rutas, ajustes = preparar(tmp_path)
    resultados = MotorSimulado(rutas, ajustes).generar_varias([peticion(0), peticion(1)])
    assert all(not r.desde_cache for r in resultados)
    assert resultados[0].imagen.tobytes() != resultados[1].imagen.tobytes()


class ClienteFalso:
    """Imita client.interactions.create sin tocar la red."""

    def __init__(self, uso=None, sin_imagen=False):
        self.llamadas = []
        self.uso = uso
        self.sin_imagen = sin_imagen
        self.interactions = SimpleNamespace(create=self._crear)

    def _crear(self, **kwargs):
        self.llamadas.append(kwargs)
        if self.sin_imagen:
            return SimpleNamespace(status="failed", output_image=None, output_text="No puedo generar eso", usage=self.uso, errors=None)
        datos = base64.b64encode(imagen.a_bytes(Image.new("RGB", (1024, 1024), "red"), "JPEG")).decode()
        return SimpleNamespace(status="completed", output_image=SimpleNamespace(data=datos), output_text="", usage=self.uso, errors=None)


def uso_falso(**datos):
    return SimpleNamespace(model_dump=lambda exclude_none=True: datos)


def test_gemini_arma_la_peticion_y_calcula_el_coste_real(tmp_path):
    rutas, ajustes = preparar(tmp_path)
    uso = uso_falso(
        total_input_tokens=3000,
        total_thought_tokens=200,
        output_tokens_by_modality=[{"modality": "image", "tokens": 1120}, {"modality": "text", "tokens": 10}],
    )
    cliente = ClienteFalso(uso=uso)
    motor = MotorGemini(rutas, ajustes, clave="x", cliente=cliente)
    r = motor.generar(peticion())
    llamada = cliente.llamadas[0]
    assert llamada["model"] == MODELO
    assert llamada["store"] is False
    assert llamada["response_format"] == {"type": "image", "aspect_ratio": "1:1", "image_size": "1K"}
    assert [b["type"] for b in llamada["input"]] == ["text", "image", "image"]
    assert r.imagen.size == (1024, 1024) and not r.estimado
    esperado = (3000 * 1.5 + 1120 * 30 + 210 * 7.5) / 1e6
    assert r.coste == pytest.approx(esperado)
    assert motor.libro.totales()["real"] == pytest.approx(esperado, abs=1e-4)


def test_gemini_sin_imagen_da_un_error_claro_y_apunta_lo_cobrado(tmp_path):
    rutas, ajustes = preparar(tmp_path)
    cliente = ClienteFalso(sin_imagen=True, uso=uso_falso(total_input_tokens=2000, total_thought_tokens=100))
    motor = MotorGemini(rutas, ajustes, clave="x", cliente=cliente)
    [r] = motor.generar_varias([peticion()])
    assert isinstance(r, ErrorMotor) and "No puedo generar eso" in str(r)
    totales = motor.libro.totales()
    assert totales["llamadas_reales"] == 1
    assert totales["real"] == pytest.approx((2000 * 1.5 + 100 * 7.5) / 1e6, abs=1e-5)


def test_presupuesto_bloquea_antes_de_llamar(tmp_path):
    rutas, ajustes = preparar(tmp_path, presupuesto_usd=0.05)
    cliente = ClienteFalso()
    motor = MotorGemini(rutas, ajustes, clave="x", cliente=cliente)
    with pytest.raises(ErrorPresupuesto):
        motor.generar_varias([peticion(i) for i in range(3)])
    assert cliente.llamadas == []
