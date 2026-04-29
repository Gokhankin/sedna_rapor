@echo off
echo 🚀 Sedna Rapor Portali (Python) Baslatiliyor...
start /B python app.py
timeout /t 3 >nul
start http://127.0.0.1:5000/
echo 📊 KPI Paneli tarayicinizda acildi. Python arka planda calisiyor.
