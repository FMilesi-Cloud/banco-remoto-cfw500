import pypdfium2 as pdfium
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import crear_app


def test_manual_incluido_legible_y_descargable(tmp_path):
    s = Settings(_env_file=None, carpeta_documentos=tmp_path, camara_motor_usb=None, camara_tablero_usb=None)
    with TestClient(crear_app(s)) as cliente:
        lista = cliente.get("/api/documentos/manual").json()
        assert len(lista) == 1 and "V3.8X" in lista[0]["titulo"]
        ruta = f"/api/documentos/manual/{lista[0]['nombre']}"
        assert cliente.get(ruta).json()["paginas"] > 200
        primera = cliente.get(f"{ruta}/pagina/1")
        assert primera.status_code == 200 and primera.headers["content-type"] == "image/png"
        descarga = cliente.get(f"{ruta}/descargar")
        assert descarga.content.startswith(b"%PDF")
        assert descarga.headers["content-disposition"].startswith("attachment")
        assert cliente.get(f"{ruta}/pagina/0").status_code == 404


def test_guias_y_banco_exponen_distintos_permisos(tmp_path):
    s = Settings(_env_file=None, carpeta_documentos=tmp_path, camara_motor_usb=None, camara_tablero_usb=None)
    with TestClient(crear_app(s)) as cliente:
        for seccion in ("guias", "banco"):
            assert cliente.get(f"/api/documentos/{seccion}").json() == []
            carpeta = tmp_path / seccion
            carpeta.mkdir()
            ruta = carpeta / f"{seccion}_prueba.pdf"
            with pdfium.PdfDocument.new() as pdf:
                pdf.new_page(200, 300).close()
                pdf.save(ruta)
            api = f"/api/documentos/{seccion}/{ruta.name}"
            assert cliente.get(f"/api/documentos/{seccion}").json() == [{"nombre": ruta.name, "titulo": f"{seccion} prueba"}]
            assert cliente.get(api).json() == {"paginas": 1}
            assert cliente.get(f"{api}/pagina/1").content.startswith(b"\x89PNG")
            assert cliente.get(f"{api}/pagina/2").status_code == 404
            descarga = cliente.get(f"{api}/descargar")
            if seccion == "guias":
                assert descarga.content == ruta.read_bytes()
            else:
                assert descarga.status_code == 404
                assert cliente.get(f"/materiales/banco/{ruta.name}").status_code == 404
