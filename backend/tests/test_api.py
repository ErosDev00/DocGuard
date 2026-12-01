import io

import docx
import pymupdf
import pytest
from PIL import Image, ImageDraw, ImageFont

from conftest import SAMPLE, analyze, login, upload
from app.ocr.engine import ocr_available


def test_auth_and_lockout(client, users):
    assert client.get("/api/documents").status_code == 401
    assert client.post("/api/auth/login", json={"email": "x@y.zz", "password": "nope"}).status_code == 401
    for _ in range(5):
        client.post("/api/auth/login", json={"email": "bob@test.local", "password": "wrong"})
    r = client.post("/api/auth/login", json={"email": "bob@test.local", "password": "Password12345"})
    assert r.status_code == 423  # compte verrouillé


def test_rbac_server_side(client, users, admin):
    rita, alice = users["rita"]["headers"], users["alice"]["headers"]
    assert client.post("/api/documents", headers=rita, files=[("files", ("a.txt", b"hello"))]).status_code == 403
    assert client.get("/api/admin/users", headers=alice).status_code == 403
    assert client.get("/api/admin/users", headers=admin).status_code == 200


def test_upload_validation(client, users):
    h = users["alice"]["headers"]
    r = client.post("/api/documents", headers=h, files=[("files", ("evil.pdf", b"MZ\x90\x00 not a pdf")),
                                                         ("files", ("a.exe", b"abc")), ("files", ("e.txt", b""))])
    assert [x["error"] for x in r.json()] == ["file_content_mismatch", "file_type_not_allowed", "file_empty"]


def test_full_workflow_txt(client, users):
    alice, bob, rita = users["alice"], users["bob"], users["rita"]
    doc = upload(client, alice["headers"], "sample.txt", SAMPLE.encode())["document"]
    a = analyze(client, alice["headers"], doc["id"])
    assert a["status"] == "done" and {"identity", "contact", "financial", "medical", "confidential"} <= set(a["summary"])
    dets = client.get(f"/api/analyses/{a['id']}/detections", headers=alice["headers"]).json()
    email = next(d for d in dets if d["value"] == "jean.dupont@example.com")
    assert email["source"].startswith("rule:email") and "jean.dupont" in email["context"]

    # accès croisé refusé, puis partage en lecture seule
    assert client.get(f"/api/documents/{doc['id']}", headers=bob["headers"]).status_code == 404
    assert client.get(f"/api/analyses/{a['id']}", headers=bob["headers"]).status_code == 404
    assert client.post(f"/api/documents/{doc['id']}/shares", headers=alice["headers"], json={"user_id": rita["id"]}).status_code == 200
    rd = client.get(f"/api/analyses/{a['id']}/detections", headers=rita["headers"]).json()
    assert all(d["masked"] and d["value"] != "jean.dupont@example.com" for d in rd)
    page = client.get(f"/api/analyses/{a['id']}/pages/1", headers=rita["headers"]).json()
    assert "jean.dupont" not in page["text"]
    assert client.patch(f"/api/detections/{email['id']}", headers=rita["headers"], json={"decision": "confirm"}).status_code == 403

    # pas de copie masquée sans détection confirmée
    r = client.post(f"/api/analyses/{a['id']}/exports", headers=alice["headers"], json={"type": "redacted", "lang": "fr"})
    assert r.status_code == 409 and r.json()["detail"] == "no_confirmed_detections"

    # revue : confirmer, rejeter, ajout manuel
    for d in dets:
        dec = "reject" if d["category"] == "confidential" else "confirm"
        assert client.patch(f"/api/detections/{d['id']}", headers=alice["headers"], json={"decision": dec}).status_code == 200
    m = client.post(f"/api/analyses/{a['id']}/detections", headers=alice["headers"],
                    json={"page": 1, "value": "EMP-4521", "category": "professional"})
    assert m.status_code == 200
    hist = client.get(f"/api/detections/{email['id']}/history", headers=alice["headers"]).json()
    assert hist[-1]["decision"] == "confirm"

    ex = client.post(f"/api/analyses/{a['id']}/exports", headers=alice["headers"], json={"type": "redacted", "lang": "en"}).json()
    red = client.get(f"/api/exports/{ex['id']}/download", headers=alice["headers"]).text
    assert "jean.dupont@example.com" not in red and "[REDACTED]" in red and "strictement confidentiel" in red

    pdf = client.post(f"/api/analyses/{a['id']}/exports", headers=rita["headers"], json={"type": "report_pdf", "lang": "fr"})
    assert pdf.status_code == 200
    body = client.get(f"/api/exports/{pdf.json()['id']}/download", headers=rita["headers"]).content
    assert body[:5] == b"%PDF-"
    csv = client.post(f"/api/analyses/{a['id']}/exports", headers=alice["headers"], json={"type": "report_csv", "lang": "en"}).json()
    text = client.get(f"/api/exports/{csv['id']}/download", headers=alice["headers"]).text
    assert "jean.dupont@example.com" not in text  # valeurs masquées dans les rapports

    # l'original n'est jamais modifié ; suppression complète
    assert client.delete(f"/api/documents/{doc['id']}", headers=bob["headers"]).status_code == 404
    assert client.delete(f"/api/documents/{doc['id']}", headers=alice["headers"]).status_code == 200
    assert client.get(f"/api/documents/{doc['id']}", headers=alice["headers"]).status_code == 404
    assert client.get(f"/api/exports/{ex['id']}/download", headers=alice["headers"]).status_code == 404


def test_docx_and_pdf_redaction(client, users):
    h = users["alice"]["headers"]
    d = docx.Document()
    d.add_paragraph("Contact : jean.dupont@example.com")
    d.add_table(rows=1, cols=1).cell(0, 0).text = "Tél : 06 12 34 56 78"
    buf = io.BytesIO(); d.save(buf)
    p = pymupdf.open(); pg = p.new_page(); pg.insert_text((72, 100), "Email: jean.dupont@example.com et IBAN FR76 3000 6000 0112 3456 7890 189")
    for name, data, kind in (("a.docx", buf.getvalue(), "docx"), ("a.pdf", p.tobytes(), "pdf")):
        doc = upload(client, h, name, data)["document"]
        a = analyze(client, h, doc["id"])
        assert a["status"] == "done", kind
        for x in client.get(f"/api/analyses/{a['id']}/detections", headers=h).json():
            client.patch(f"/api/detections/{x['id']}", headers=h, json={"decision": "confirm"})
        ex = client.post(f"/api/analyses/{a['id']}/exports", headers=h, json={"type": "redacted", "lang": "fr"}).json()
        out = client.get(f"/api/exports/{ex['id']}/download", headers=h).content
        text = pymupdf.open(stream=out, filetype="pdf")[0].get_text() if kind == "pdf" else \
            "\n".join(p.text for p in docx.Document(io.BytesIO(out)).paragraphs) + docx.Document(io.BytesIO(out)).tables[0].cell(0, 0).text
        assert "jean.dupont" not in text and "06 12" not in text and "3000 6000" not in text, kind


@pytest.mark.skipif(not ocr_available(), reason="Tesseract absent")
def test_ocr_image(client, users):
    h = users["alice"]["headers"]
    img = Image.new("RGB", (1000, 220), "white")
    ImageDraw.Draw(img).text((20, 40), "Email: marc.durand@example.com", fill="black",
                             font=ImageFont.load_default(size=40))
    buf = io.BytesIO(); img.save(buf, "PNG")
    doc = upload(client, h, "scan.png", buf.getvalue())["document"]
    a = analyze(client, h, doc["id"])
    assert a["pages"][0]["method"] == "ocr"
    dets = client.get(f"/api/analyses/{a['id']}/detections", headers=h).json()
    assert any(d["category"] == "contact" and d["origin"] == "ocr" for d in dets)


def test_admin_rules_settings_and_audit(client, admin):
    r = client.post("/api/admin/rules", headers=admin, json={"name": "Dossier", "pattern": r"DOS-\d{6}", "category": "official_id"})
    assert r.status_code == 200
    assert client.post("/api/admin/rules", headers=admin, json={"name": "bad", "pattern": "(", "category": "identity"}).status_code == 422
    assert client.put("/api/admin/settings", headers=admin, json={"retention_days": 7}).json()["retention_days"] == 7
    assert client.patch("/api/admin/categories/medical", headers=admin, json={"threshold": 0.9}).json()["threshold"] == 0.9
    log = client.get("/api/admin/audit", headers=admin).json()
    assert log and "value" not in log[0] and "jean" not in str(log)  # aucun contenu sensible dans l'audit
