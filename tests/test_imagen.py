import cv2
import numpy as np
from PIL import Image

from postal import imagen


def textura(lado=1024, semilla=0):
    """Manchas suaves al azar: algo con estructura para que el alineado tenga dónde agarrarse."""
    rng = np.random.default_rng(semilla)
    pequena = rng.integers(0, 255, (lado // 32, lado // 32, 3), dtype=np.uint8)
    return np.asarray(Image.fromarray(pequena).resize((lado, lado), Image.BICUBIC))


CABEZA = (412, 380, 612, 640)


def test_caja_recorte_es_cuadrada_cabe_y_contiene_la_cabeza():
    for cabeza in [(10, 10, 110, 130), (1900, 1400, 1990, 1490), (900, 700, 1000, 820)]:
        x, y, lado = imagen.caja_recorte(cabeza, 2.5, 2000, 1500)
        assert 0 <= x and 0 <= y and x + lado <= 2000 and y + lado <= 1500
        assert x <= cabeza[0] and y <= cabeza[1] and cabeza[2] <= x + lado and cabeza[3] <= y + lado


def test_rotar_y_rotar_caja_coinciden():
    """Una marca dentro de una caja sigue dentro de la caja girada, para los tres giros."""
    base = np.zeros((1024, 1024, 3), np.uint8)
    caja = (100, 600, 300, 900)
    base[600:900, 100:300] = (255, 0, 0)
    for grados in (90, 180, 270):
        girada = np.asarray(imagen.rotar(Image.fromarray(base), grados))
        x0, y0, x1, y1 = (int(round(v)) for v in imagen.rotar_caja(caja, grados, 1024))
        assert (x1 - x0, y1 - y0) == ((300, 200) if grados in (90, 270) else (200, 300))
        assert (girada[y0 + 5:y1 - 5, x0 + 5:x1 - 5, 0] == 255).all()
        assert girada[..., 0].sum() == base[..., 0].sum()
        vuelta = np.asarray(imagen.rotar(Image.fromarray(girada), -grados))
        assert (vuelta == base).all()


def test_caja_recorte_no_supera_la_escena():
    x, y, lado = imagen.caja_recorte((0, 0, 900, 900), 3, 1000, 800)
    assert lado == 800 and y == 0 and x + lado <= 1000


def test_alinear_recupera_desplazamiento_y_escala():
    ref = textura()
    m = np.float32([[1.01, 0, 7], [0, 1.01, -5]])
    movida = cv2.warpAffine(ref, m, (1024, 1024), borderMode=cv2.BORDER_REFLECT)
    excluir = imagen.mascara_elipse(1024, CABEZA, 1.0, 0.0)
    alineada, info = imagen.alinear(movida, ref, excluir)
    assert info["ok"], info
    zona = (slice(100, 900), slice(100, 900))
    antes = np.abs(movida[zona].astype(int) - ref[zona]).mean()
    despues = np.abs(alineada[zona].astype(int) - ref[zona]).mean()
    assert despues < antes * 0.25


def test_corregir_deriva_quita_un_tinte_global():
    ref = textura(semilla=1)
    tenida = np.clip(ref.astype(np.float32) * [1.08, 0.92, 1.04] + 8, 0, 255).astype(np.uint8)
    corregida, info = imagen.corregir_deriva(tenida, ref, imagen.zona_lejana(1024, CABEZA, 1.3))
    error_antes = np.abs(tenida.astype(float) - ref).mean()
    error_despues = np.abs(corregida.astype(float) - ref).mean()
    assert info["familias"] > 3
    assert error_despues < error_antes * 0.35, (error_antes, error_despues)


def test_corregir_deriva_ignora_contenido_nuevo_en_la_zona_lejana():
    ref = textura(semilla=4)
    cand = np.clip(ref.astype(np.float32) * [1.05, 0.95, 1.0] + 5, 0, 255).astype(np.uint8)
    cand[880:1000, :] = (70, 45, 30)  # una melena enorme que cae en la zona lejana
    corregida, _ = imagen.corregir_deriva(cand, ref, imagen.zona_lejana(1024, CABEZA, 1.3))
    limpia = (slice(0, 300), slice(0, 1024))
    assert np.abs(corregida[limpia].astype(float) - ref[limpia]).mean() < 3
    # la melena no se "corrige" hacia los colores del fondo
    assert np.abs(corregida[950, 500].astype(int) - (70, 45, 30)).max() < 25


def test_deriva_desigual_no_tine_la_piel_ni_deja_halo():
    """Caso de la prueba real con la foto de Pablo: el modelo avivó el rojo del fondo, aclaró
    el jersey y dibujó una cabeza más grande que la del figurante."""
    rojo, jersey, piel_vieja = (120, 30, 40), (70, 160, 120), (212, 192, 172)
    rojo_vivo, jersey_claro, piel, barba = (200, 45, 55), (150, 215, 150), (210, 150, 110), (60, 45, 40)
    ref = np.zeros((1024, 1024, 3), np.uint8)
    ref[:] = rojo
    ref[760:, :] = jersey
    cv2.ellipse(ref, (512, 510), (100, 130), 0, 0, 360, piel_vieja, -1)
    cand = np.zeros_like(ref)
    cand[:] = rojo_vivo
    cand[760:, :] = jersey_claro
    cv2.ellipse(cand, (512, 500), (150, 175), 0, 0, 360, piel, -1)
    cv2.ellipse(cand, (512, 600), (110, 70), 0, 0, 180, barba, -1)
    parche, info = imagen.construir_parche(Image.fromarray(cand), Image.fromarray(ref), CABEZA, 1024, 1.3, 0.25, False, True, True)
    final = np.asarray(imagen.componer(Image.fromarray(ref), [(parche, 0, 0)])).astype(int)
    assert info["color"]["familias"] == 2
    assert np.abs(final[420, 512] - piel).max() < 12  # frente: piel del modelo, sin teñir
    assert np.abs(final[500, 370] - piel).max() < 12  # lateral de la cabeza grande, fuera de la elipse
    assert np.abs(final[500, 674] - rojo).max() < 12  # justo al lado de la cabeza: sin halo rojo vivo
    assert np.abs(final[900, 512] - jersey).max() < 12  # jersey con su color original


def test_mascara_automatica_incluye_el_pelo_largo():
    """Caso de la primera prueba real: el modelo dibuja una melena que baja más allá de la
    elipse de la cabeza. Con la máscara automática se pega entera; sin ella, se corta."""
    recorte = np.zeros((1024, 1024, 3), np.uint8)
    recorte[:] = (120, 30, 40)
    cand = recorte.copy()
    x0, y0, x1, y1 = CABEZA
    cand[y0:y1, x0:x1] = (240, 200, 170)  # cara nueva
    cand[y0:y1 + 220, x0 - 40:x0 + 10] = (70, 45, 30)  # melena por la izquierda
    pelo = (760, 397)  # fuera de la elipse, dentro de la zona máxima
    args = (Image.fromarray(cand), Image.fromarray(recorte), CABEZA, 1024, 1.3, 0.2, False, False)
    con, info = imagen.construir_parche(*args, True)
    sin, _ = imagen.construir_parche(*args, False)
    a_con, a_sin = np.asarray(con.getchannel("A")), np.asarray(sin.getchannel("A"))
    assert a_con[pelo] > 240 and a_sin[pelo] < 15
    assert a_con[50, 50] == 0 and info["auto_px"] > 0


def test_parche_transparente_fuera_y_opaco_en_la_cabeza():
    recorte = Image.fromarray(textura(semilla=2))
    parche, info = imagen.construir_parche(recorte, recorte, CABEZA, lado=300, escala_mascara=1.2, difuminado=0.2)
    assert parche.size == (300, 300) and parche.mode == "RGBA"
    alfa = np.asarray(parche.getchannel("A"))
    assert alfa[0, 0] == 0 and alfa[-1, -1] == 0
    assert alfa[150, 150] == 255
    assert info["alineado"]["ok"]


def test_componer_respeta_el_orden_de_las_capas():
    escena = Image.new("RGB", (100, 100), (0, 0, 0))
    rojo = Image.new("RGBA", (50, 50), (255, 0, 0, 255))
    azul = Image.new("RGBA", (50, 50), (0, 0, 255, 255))
    final = imagen.componer(escena, [(rojo, 10, 10), (azul, 30, 30)])
    assert final.getpixel((40, 40)) == (0, 0, 255)
    assert final.getpixel((15, 15)) == (255, 0, 0)
    assert final.getpixel((90, 5)) == (0, 0, 0)
