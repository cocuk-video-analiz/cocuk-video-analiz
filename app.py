import os
import json
import time
import uuid
from flask import Flask, request, render_template, jsonify
from google import genai
from google.genai import types

app = Flask(__name__, template_folder=".")
UPLOAD_FOLDER = "uploads"
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

API_KEY = "AQ.Ab8RN6Lv6e1plPbRwDGG8Z2ebqxf2TEa_amwv6iumvld0VvsBw"
client = genai.Client(api_key=API_KEY)

PEDAGOJIK_PROMPT = """
Sen çocuk gelişimi, medya okuryazarlığı ve değerler eğitimi alanında uzman bir pedagogsın.
Verilen bu kısa animasyon/çizgi filmi görsel ve işitsel açıdan baştan sona analiz et.
Cevabını SADECE geçerli bir JSON formatında ver. Başka hiçbir açıklama yazma.
JSON şeması:
{
  "genel_puan": 8.5,
  "onerilen_yas": "4-7 Yaş",
  "kisa_ozet": "Videonun 2-3 cümlelik pedagojik özeti.",
  "olumlu_puanlar": {
    "Degerler_Egitimi": 9,
    "Empati_ve_Yardimlasma": 8,
    "Dil_ve_Iletisim": 9,
    "Duygusal_Guvenlik": 8,
    "Ekran_Sagligi": 7
  },
  "risk_puanlari": {
    "Fiziksel_Sozel_Siddet": 1,
    "Korku_ve_Kaygi": 2,
    "Olumsuz_Rol_Model": 1,
    "Asiri_Uyaran_Hizi": 3
  },
  "olumlu_bulgular": ["Madde 1", "Madde 2"],
  "zararli_ve_aykiri_bulgular": ["Varsa zararlı durumlar, yoksa 'Zararlı unsur tespit edilmedi' yaz"],
  "ekran_sagligi_yorumu": "Sahne geçiş hızı, renk parlaklığı ve ses temposu değerlendirmesi.",
  "kritik_sahneler": [
    {"zaman": "00:45", "tur": "Olumlu", "aciklama": "Örnek olumlu sahne açıklaması."},
    {"zaman": "01:20", "tur": "Dikkat", "aciklama": "Örnek dikkat gerektiren sahne açıklaması."}
  ]
}
"""

def analiz_yap_youtube(yt_url):
    video_part = types.Part.from_uri(file_uri=yt_url, mime_type="video/*")
    response = client.models.generate_content(
        model="gemini-3.5-flash-lite",
        contents=[video_part, PEDAGOJIK_PROMPT],
        config={"response_mime_type": "application/json"}
    )
    return json.loads(response.text)

def analiz_yap_dosya(file):
    ext = os.path.splitext(file.filename)[1].lower()
    if not ext or not ext.isascii():
        ext = ".mp4"
    safe_name = f"video_{uuid.uuid4().hex[:8]}{ext}"
    filepath = os.path.join(UPLOAD_FOLDER, safe_name)
    file.save(filepath)
    try:
        uploaded = client.files.upload(file=filepath, config={"display_name": safe_name})
        while uploaded.state.name == "PROCESSING":
            time.sleep(3)
            uploaded = client.files.get(name=uploaded.name)
        if uploaded.state.name == "FAILED":
            raise Exception("Video işlenirken hata oluştu.")
        response = client.models.generate_content(
            model="gemini-3.5-flash-lite",
            contents=[uploaded, PEDAGOJIK_PROMPT],
            config={"response_mime_type": "application/json"}
        )
        sonuc = json.loads(response.text)
        client.files.delete(name=uploaded.name)
        return sonuc
    finally:
        if os.path.exists(filepath):
            os.remove(filepath)

# 1. WEB ARAYÜZÜ ROTASI
@app.route("/", methods=["GET", "POST"])
def index():
    data = None
    error = None
    if request.method == "POST":
        input_type = request.form.get("input_type", "youtube")
        try:
            if input_type == "youtube":
                yt_url = request.form.get("youtube_url", "").strip()
                if not yt_url:
                    raise Exception("Lütfen geçerli bir YouTube bağlantısı girin.")
                data = analiz_yap_youtube(yt_url)
            else:
                file = request.files.get("video")
                if not file or file.filename == "":
                    raise Exception("Lütfen bir video dosyası seçin.")
                data = analiz_yap_dosya(file)
        except Exception as e:
            error = str(e)
    return render_template("index.html", data=data, error=error)

# 2. MOBİL UYGULAMA (MIT APP INVENTOR) İÇİN JSON API ROTASI
@app.route("/api/analiz", methods=["POST"])
def api_analiz():
    try:
        # Durum A: Telefondan video dosyası (MP4) gönderildiyse
        if "video" in request.files:
            file = request.files["video"]
            if file.filename == "":
                return jsonify({"durum": "hata", "mesaj": "Dosya seçilmedi."}), 400
            sonuc = analiz_yap_dosya(file)
            return jsonify({"durum": "basarili", "rapor": sonuc})

        # Durum B: Telefondan JSON formatında YouTube linki gönderildiyse
        icerik = request.get_json(silent=True) or {}
        yt_url = icerik.get("youtube_url", "").strip()
        if yt_url:
            sonuc = analiz_yap_youtube(yt_url)
            return jsonify({"durum": "basarili", "rapor": sonuc})

        return jsonify({"durum": "hata", "mesaj": "youtube_url veya video dosyası gönderilmelidir."}), 400

    except Exception as e:
        return jsonify({"durum": "hata", "mesaj": str(e)}), 500

if __name__ == "__main__":
    app.run(debug=True, host="0.0.0.0", port=5000)
