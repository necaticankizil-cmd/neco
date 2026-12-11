import cv2
import serial
import time
import threading
from datetime import datetime
from pymongo import MongoClient
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import Select

# --- AYARLAR ---
COM_PORT = "COM10"  # Farklı COM portundaysa burayı güncelle
BAUD_RATE = 9600
MONGO_URI = "mongodb+srv://necaticankizil_db_user:J6yrWovrhWoQPM7e@cluster0.qskzkda.mongodb.net/?retryWrites=true&w=majority&appName=Cluster0"

EGE_DERS_URL = "https://kimlik.ege.edu.tr/Identity/Account/Login?ReturnUrl=%2F"
KULLANICI_ADI = "kullanıcı"
SIFRE = "şfre"

# 1. STM32 Seri Port Bağlantısı
try:
    stm32 = serial.Serial(COM_PORT, BAUD_RATE, timeout=1)
    time.sleep(2)
    print(f"[BİLGİ] STM32 {COM_PORT} portuna bağlandı.")
except Exception as e:
    print(f"[UYARI] STM32 bağlantısı kurulamadı: {e}")
    stm32 = None

# 2. NoSQL (MongoDB) Bağlantısı
try:
    client = MongoClient(MONGO_URI, serverSelectionTimeoutMS=3000, connectTimeoutMS=3000)
    db = client["dikkat_takip_db"]
    koleksiyon = db["derse_giris_kayitlari"]
    print("[BİLGİ] MongoDB bulut veritabanı hazır.")
except Exception as e:
    print(f"[UYARI] MongoDB bağlantısı kurulamadı: {e}")
    koleksiyon = None

def ege_derse_otomatik_gir():
    try:
        print("[CHROME] kimlik.ege.edu.tr açılıyor, lütfen bekleyin...")
        options = webdriver.ChromeOptions()
        options.add_experimental_option("detach", True)
        driver = webdriver.Chrome(options=options)
        driver.maximize_window()
        driver.get(EGE_DERS_URL)
        time.sleep(3)

        # 1. Kullanıcı adı ve şifre kutularını bul ve doldur
        inputlar = driver.find_elements(By.TAG_NAME, "input")
        kullanici_kutusu = None
        sifre_kutusu = None

        for inp in inputlar:
            tip = inp.get_attribute("type")
            if tip in ["text", "email"] and inp.is_displayed() and kullanici_kutusu is None:
                kullanici_kutusu = inp
            elif tip == "password" and inp.is_displayed() and sifre_kutusu is None:
                sifre_kutusu = inp
            elif tip == "checkbox" and inp.is_displayed():
                if not inp.is_selected():
                    inp.click()

        # 2. Uzantı seçim kutusu varsa ogrenci.ege.edu.tr seç
        selectler = driver.find_elements(By.TAG_NAME, "select")
        for sel in selectler:
            if sel.is_displayed():
                try:
                    Select(sel).select_by_visible_text("ogrenci.ege.edu.tr")
                except Exception:
                    pass

        if kullanici_kutusu and sifre_kutusu:
            kullanici_kutusu.clear()
            kullanici_kutusu.send_keys(KULLANICI_ADI)
            time.sleep(0.3)
            sifre_kutusu.clear()
            sifre_kutusu.send_keys(SIFRE)
            time.sleep(0.3)

            # Giriş butonuna tıkla (veya Enter gönder)
            butonlar = driver.find_elements(By.TAG_NAME, "button")
            tiklandi = False
            for btn in butonlar:
                if btn.is_displayed() and "Giriş" in btn.text:
                    btn.click()
                    tiklandi = True
                    break
            if not tiklandi:
                sifre_kutusu.send_keys(Keys.RETURN)

            print("[BAŞARILI] kimlik.ege.edu.tr girişi tamamlandı!")
        else:
            print("[UYARI] Giriş kutuları bulunamadı.")
    except Exception as e:
        print(f"[CHROME HATA] {e}")

# 3. OpenCV Yüz Algılama Modeli
yuz_cascade = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")

cap = cv2.VideoCapture(0)
cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)

cv2.namedWindow("Ege Ders Yuz Tanima Giris Sistemi", cv2.WINDOW_NORMAL)
cv2.setWindowProperty("Ege Ders Yuz Tanima Giris Sistemi", cv2.WND_PROP_TOPMOST, 1)

yuz_sayaci = 0
giris_yapildi = False

print("\n[SİSTEM HAZIR] Önce kamera açıldı. Yüzünüz 1.5 saniye algılanınca Chrome açılıp giriş yapacak.\n")

while cap.isOpened():
    ret, frame = cap.read()
    if not ret:
        break

    frame = cv2.flip(frame, 1)
    gri = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)

    yuzler = yuz_cascade.detectMultiScale(gri, scaleFactor=1.2, minNeighbors=5, minSize=(100, 100))

    if len(yuzler) > 0:
        (x, y, w, h) = max(yuzler, key=lambda rect: rect[2] * rect[3])
        cv2.rectangle(frame, (x, y), (x + w, y + h), (0, 255, 0), 3)
        yuz_sayaci += 1

        if not giris_yapildi:
            cv2.putText(frame, f"YUZ DOGRULANIYOR... ({yuz_sayaci}/15)", (15, 45), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 255), 2)
        else:
            cv2.putText(frame, "GIRIS YAPILDI - LED ACIK!", (15, 45), cv2.FONT_HERSHEY_SIMPLEX, 0.75, (0, 255, 0), 2)

        if yuz_sayaci >= 15 and not giris_yapildi:
            giris_yapildi = True
            cv2.setWindowProperty("Ege Ders Yuz Tanima Giris Sistemi", cv2.WND_PROP_TOPMOST, 0)

            if stm32:
                stm32.write(b'1')
                print("[STM32] LED YAKILDI!")

            if koleksiyon is not None:
                try:
                    kayit = {
                        "tarih": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                        "ogrenci_no": KULLANICI_ADI,
                        "durum": "YUZ ALGILANDI - EGE DERSE GIRIS YAPILDI",
                        "led_durumu": "ACIK"
                    }
                    koleksiyon.insert_one(kayit)
                    print(f"[DB KAYIT] {kayit}")
                except Exception:
                    print("[DB UYARI] Okul ağı MongoDB'yi engelliyor (Hotspot açarsanız veritabanına da yazar).")

            threading.Thread(target=ege_derse_otomatik_gir, daemon=True).start()
    else:
        if not giris_yapildi:
            yuz_sayaci = 0
        cv2.putText(frame, "Kamera Hazir - Yuz Bekleniyor...", (15, 45), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 0), 2)

    cv2.imshow("Ege Ders Yuz Tanima Giris Sistemi", frame)

    tus = cv2.waitKey(1) & 0xFF
    if tus == ord('q'):
        break
    elif tus == ord('r') and koleksiyon is not None:
        try:
            print("\n--- SON 5 DERSE GİRİŞ KAYDI (MONGODB) ---")
            for kayit in koleksiyon.find().sort("_id", -1).limit(5):
                print(kayit)
            print("-----------------------------------------\n")
        except Exception:
            print("[DB UYARI] Okuma için telefon Hotspot internetine bağlanın.")

cap.release()
cv2.destroyAllWindows()
if stm32:
    stm32.write(b'0')
    stm32.close()