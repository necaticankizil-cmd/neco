import cv2
import serial
import time
from datetime import datetime
from pymongo import MongoClient

# --- AYARLAR ---
COM_PORT = "COM10"
BAUD_RATE = 9600
MONGO_URI = "mongodb+srv://necaticankizil_db_user:J6yrWovrhWoQPM7e@cluster0.qskzkda.mongodb.net/?retryWrites=true&w=majority&appName=Cluster0"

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
    client = MongoClient(MONGO_URI)
    db = client["dikkat_takip_db"]
    koleksiyon = db["uyku_kayitlari"]
    print("[BİLGİ] MongoDB bulut veritabanına bağlandı.")
except Exception as e:
    print(f"[HATA] MongoDB bağlantı hatası: {e}")
    koleksiyon = None

# 3. OpenCV Yüz ve Göz Algılama Modelleri (Senin beğendiğin istikrarlı model)
yuz_cascade = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
goz_cascade = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_eye_tree_eyeglasses.xml")

cap = cv2.VideoCapture(0)
cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)

goz_kapali_baslangic = None
acik_kare_sayaci = 0
alarm_aktif = False
UYKU_SURESI_ESIGI = 2.0  # Gözler 2 saniye kapalı kalınca alarm verir

print("\n[SİSTEM HAZIR - UYKU VE DİKKAT TAKİP SİSTEMİ]")
print("- Kameraya bakın. Gözlerinizi 2 saniye kapatırsanız STM32 LED yanar ve veritabanına kaydedilir.")
print("- Geçmiş uyku kayıtlarını okumak için 'r', çıkmak için 'q' tuşuna basın.\n")

while cap.isOpened():
    ret, frame = cap.read()
    if not ret:
        break

    frame = cv2.flip(frame, 1)
    gri = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)

    # Yüzleri tespit et
    yuzler = yuz_cascade.detectMultiScale(gri, scaleFactor=1.2, minNeighbors=5, minSize=(100, 100))

    if len(yuzler) > 0:
        # En büyük yüzü (kameraya bakan kişiyi) seç
        (x, y, w, h) = max(yuzler, key=lambda rect: rect[2] * rect[3])
        cv2.rectangle(frame, (x, y), (x + w, y + h), (255, 200, 0), 2)

        # Senin istikrarlı kodundaki göz arama alanı
        ust_yuz_gri = gri[y:y + int(h * 0.55), x:x + w]
        ust_yuz_renkli = frame[y:y + int(h * 0.55), x:x + w]

        # minNeighbors=5 ile orta mesafeden iki gözü de algılar ama düz kapalı gözde titreme yapmaz
        gozler = goz_cascade.detectMultiScale(ust_yuz_gri, scaleFactor=1.1, minNeighbors=5, minSize=(20, 20))

        if len(gozler) > 0:
            for (gx, gy, gw, gh) in gozler:
                cv2.rectangle(ust_yuz_renkli, (gx, gy), (gx + gw, gy + gh), (0, 255, 0), 2)

            acik_kare_sayaci += 1
            # Gözlerini normal kapattığında 1 karelik gölge hatasıyla süre sıfırlanmasın diye 4 kare bekle
            if acik_kare_sayaci >= 4:
                goz_kapali_baslangic = None
                if alarm_aktif:
                    alarm_aktif = False
                    if stm32:
                        stm32.write(b'0')

            if goz_kapali_baslangic is None:
                cv2.putText(frame, "DURUM: DIKKATLI (Gozler Acik)", (20, 45), cv2.FONT_HERSHEY_SIMPLEX, 0.75, (0, 255, 0), 2)

        else:
            acik_kare_sayaci = 0
            if goz_kapali_baslangic is None:
                goz_kapali_baslangic = time.time()

            gecen_sure = time.time() - goz_kapali_baslangic

            if gecen_sure >= UYKU_SURESI_ESIGI:
                cv2.putText(frame, f"UYKU ALGILANDI! ({gecen_sure:.1f} sn)", (20, 45), cv2.FONT_HERSHEY_SIMPLEX, 0.85, (0, 0, 255), 3)

                if not alarm_aktif:
                    alarm_aktif = True
                    if stm32:
                        stm32.write(b'1')
                    if koleksiyon is not None:
                        kayit = {
                            "tarih": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                            "durum": "UYUKLAMA / DIKKAT KAYBI ALGILANDI",
                            "kapali_kalma_suresi_sn": round(gecen_sure, 1),
                            "led_durumu": "ACIK"
                        }
                        koleksiyon.insert_one(kayit)
                        print(f"[DB KAYIT] {kayit}")
            else:
                cv2.putText(frame, f"Gozler Kapali... ({gecen_sure:.1f} sn)", (20, 45), cv2.FONT_HERSHEY_SIMPLEX, 0.75, (0, 255, 255), 2)
    else:
        goz_kapali_baslangic = None
        acik_kare_sayaci = 0
        if alarm_aktif:
            alarm_aktif = False
            if stm32:
                stm32.write(b'0')
        cv2.putText(frame, "Yuz Araniyor...", (20, 45), cv2.FONT_HERSHEY_SIMPLEX, 0.75, (200, 200, 200), 2)

    cv2.imshow("Akilli Uyku ve Dikkat Takip Sistemi", frame)

    tus = cv2.waitKey(1) & 0xFF
    if tus == ord('q'):
        break
    elif tus == ord('r') and koleksiyon is not None:
        print("\n--- SON 5 UYKU / DİKKAT KAYDI (MONGODB) ---")
        for kayit in koleksiyon.find().sort("_id", -1).limit(5):
            print(kayit)
        print("-------------------------------------------\n")

cap.release()
cv2.destroyAllWindows()
if stm32:
    stm32.write(b'0')
    stm32.close()