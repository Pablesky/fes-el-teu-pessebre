import json
import sys
import unicodedata
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "herramientas"))
import datos_pessebre  # noqa: E402
from postal.ajustes import ASPECTOS  # noqa: E402


def escribir(carpeta: Path, reparto: dict, montaje: dict) -> None:
    carpeta.mkdir(parents=True, exist_ok=True)
    (carpeta / "reparto.json").write_text(json.dumps(reparto, ensure_ascii=False), encoding="utf-8")
    (carpeta / "montaje.json").write_text(json.dumps(montaje, ensure_ascii=False), encoding="utf-8")


@pytest.fixture
def datos(tmp_path, monkeypatch):
    monkeypatch.setattr(datos_pessebre, "PROYECTO", tmp_path)
    monkeypatch.setattr(datos_pessebre, "DATOS", tmp_path / "trabajo" / "pessebre")
    return tmp_path / "trabajo" / "pessebre"


def papel(persona, alto=100, **extra):
    return {"persona": persona, "papel": "x", "aspecto": "3:4", "alto_mm": alto, "descripcion": "d"} | extra


def test_reparto_va_por_papeles_y_salta_los_vacios(datos):
    ines = unicodedata.normalize("NFD", "Inés")  # como lo puede guardar macOS
    escribir(datos, {"papeles": {"nen_jesus": papel("Jorge", 52, alto_postal_mm=72), "angel": papel(""), "caganer": papel(ines, 72)}},
             {"figuras": {}})
    gente = datos_pessebre.reparto()
    assert list(gente) == ["Jorge", "Inés"]
    assert gente["Jorge"]["rol"] == "nen_jesus" and gente["Jorge"]["alto_postal_mm"] == 72
    assert gente["Inés"]["alto_postal_mm"] == 72  # sin alto_postal_mm, el de papel


def test_una_persona_no_puede_hacer_dos_papeles(datos):
    escribir(datos, {"papeles": {"angel": papel("Ana"), "caganer": papel("Ana")}}, {"figuras": {}})
    with pytest.raises(SystemExit, match="dos papeles"):
        datos_pessebre.reparto()


def test_figuras_y_hojas_pasan_de_papeles_a_personas(datos, capsys):
    montaje = {"figuras": {"angel": {"x": 1, "y": 2}, "caganer": {"x": 3, "y": 4}, "Pau": {"x": 5, "y": 6}},
               "hojas": [[["angel"], ["pastor", "caganer"]], [["caganer"]]]}
    escribir(datos, {"papeles": {"angel": papel("Ana"), "caganer": papel(""), "pastor": papel("Pau")}}, montaje)
    gente = datos_pessebre.reparto()
    # caganer no tiene a nadie (y su hoja se queda vacía); "Pau" es una clave por persona, como en los montajes de antes
    assert datos_pessebre.figuras(gente) == {"Ana": {"x": 1, "y": 2}, "Pau": {"x": 5, "y": 6}}
    assert datos_pessebre.hojas(gente) == [[["Ana"], ["Pau"]]]
    assert "aviso" not in capsys.readouterr().out


def test_avisa_si_un_papel_no_tiene_sitio(datos, capsys):
    escribir(datos, {"papeles": {"angel": papel("Ana")}}, {"figuras": {}, "hojas": []})
    gente = datos_pessebre.reparto()
    assert datos_pessebre.figuras(gente) == {} and datos_pessebre.hojas(gente) == []
    salida = capsys.readouterr().out
    assert "no tiene sitio en montaje.json" in salida and "no está en las hojas" in salida


def test_sin_datos_explica_como_empezar(datos):
    with pytest.raises(SystemExit, match="preparar"):
        datos_pessebre.reparto()


def test_el_ejemplo_es_coherente_y_no_lleva_nombres():
    reparto = json.loads((datos_pessebre.EJEMPLO / "reparto.json").read_text(encoding="utf-8"))
    montaje = json.loads((datos_pessebre.EJEMPLO / "montaje.json").read_text(encoding="utf-8"))
    papeles = reparto["papeles"]
    assert all(p["persona"] == "" for p in papeles.values())
    assert all(p["aspecto"] in ASPECTOS and p["alto_mm"] > 0 and p["descripcion"] for p in papeles.values())
    assert set(montaje["figuras"]) == set(papeles)
    en_hojas = [rol for hoja in montaje["hojas"] for fila in hoja for rol in fila]
    assert sorted(en_hojas) == sorted(papeles)
    assert (datos_pessebre.EJEMPLO / "fondo.jpg").exists()


def test_la_guia_del_chat_de_gemini_esta_al_dia():
    import pessebre

    guia = (datos_pessebre.PROYECTO / "figuretes_amb_gemini.md").read_text(encoding="utf-8")
    reparto = json.loads((datos_pessebre.EJEMPLO / "reparto.json").read_text(encoding="utf-8"))
    for papel in reparto["papeles"].values():
        assert f"## {papel['papel']}" in guia and pessebre.texto_chat(papel) in guia
