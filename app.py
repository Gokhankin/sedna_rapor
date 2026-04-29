import os
from flask import Flask, render_template, request, send_file, jsonify
import pandas as pd
import pyodbc
from datetime import datetime
from io import BytesIO
from dotenv import load_dotenv

load_dotenv()

app = Flask(__name__)

# DB Settings
DB_SERVER = os.getenv('DB_SERVER', '192.168.0.41')
DB_PORT = os.getenv('DB_PORT', '1433')
DB_NAME = os.getenv('DB_NAME', 'SednaAdakoy')
DB_USER = os.getenv('DB_USER', 'gokhan')
DB_PASSWORD = os.getenv('DB_PASSWORD', 'Ad!!2025!!')

report_mapping = {
    '11001': {
        'name': 'Room Type Forecast Raporu',
        'proc': '0101003_RoomTypeForecastAnalysis_OR',
        'query': "EXEC [0101003_RoomTypeForecastAnalysis_OR] @DateBegin=?, @DateEnd=?, @CompanyRecId=1"
    },
    '101001': {
        'name': 'General Forecast Analys (Only Reservation)',
        'proc': '0101001_GeneralForecastAnalysis_OR',
        'query': "EXEC [0101001_GeneralForecastAnalysis_OR] @DateBegin=?, @DateEnd=?, @CompanyRecId=1"
    },
    '445': {
        'name': 'Cancel Reservation Report',
        'proc': '0201002_CancelReservationReport',
        'query': "EXEC [0201002_CancelReservationReport] @CancelBegin=?, @CancelEnd=?, @CompanyRecId=1"
    },
    '0101005': {
        'name': 'Nationality Forecast Analysis (Only Reservation)',
        'proc': '0101005_NationalityForecastAnalysis_OR',
        'query': "EXEC [0101005_NationalityForecastAnalysis_OR] @DateBegin=?, @DateEnd=?, @CompanyRecId=1"
    },
    '0101006': {
        'name': 'Board Type Forecast Only Reservation',
        'proc': '0101006_BoardTypeForecastAnalysis_OR',
        'query': "EXEC [0101006_BoardTypeForecastAnalysis_OR] @DateBegin=?, @DateEnd=?, @CompanyRecId=1"
    },
    '0103901_A': {
        'name': 'Accommodation Analysis Report (Acente Bazında)',
        'proc': '0103901_AccommodationAnalysis',
        'query': "EXEC [0103901_AccommodationAnalysis] @StayBegin=?, @StayEnd=?, @CompanyRecId=1"
    },
    '0103901_B': {
        'name': 'Accommodation Analysis Report (Acente Ve Bord Tipi Bazında)',
        'proc': '0103901_AccommodationAnalysis',
        'query': "EXEC [0103901_AccommodationAnalysis] @StayBegin=?, @StayEnd=?, @CompanyRecId=1"
    },
    '03011007': {
        'name': 'Department Revenue Tax Detail Report',
        'proc': '0301007_DepartmentRevenueTaxDetailReport',
        'query': "EXEC [0301007_DepartmentRevenueTaxDetailReport] @DateBegin=?, @DateEnd=?, @CompanyRecId=1"
    }
}

def get_connection():
    conn_str = (
        f"DRIVER={{ODBC Driver 18 for SQL Server}};"
        f"SERVER={DB_SERVER},{DB_PORT};"
        f"DATABASE={DB_NAME};"
        f"UID={DB_USER};"
        f"PWD={DB_PASSWORD};"
        "TrustServerCertificate=yes;"
    )
    return pyodbc.connect(conn_str)

def run_sp_with_defaults(cursor, proc_name, start_date, end_date):
    # Prosedürlerin içindeki '12.31.2099' gibi İngiliz formatındaki tarih buglarını önlemek için
    cursor.execute("SET DATEFORMAT mdy")
    
    cursor.execute("""
        SELECT PARAMETER_NAME, DATA_TYPE 
        FROM INFORMATION_SCHEMA.PARAMETERS 
        WHERE SPECIFIC_NAME = ?
    """, (proc_name,))
    
    params = cursor.fetchall()
    exec_params = []
    
    start_date_str = start_date.strftime('%Y-%m-%d')
    end_date_str = end_date.strftime('%Y-%m-%d')
    
    for p in params:
        p_name = p[0]
        p_type = p[1].lower()
        p_name_lower = p_name.lower()
        
        if 'date' in p_type or 'datetime' in p_type:
            if 'end' in p_name_lower or 'stop' in p_name_lower:
                exec_params.append(f"{p_name}='{end_date_str}'")
            else:
                exec_params.append(f"{p_name}='{start_date_str}'")
        elif p_name_lower == '@companyrecid':
            exec_params.append(f"{p_name}=1")
        elif 'int' in p_type or 'numeric' in p_type or 'decimal' in p_type or 'float' in p_type:
            # Sedna raporlarında -1 değeri "Tümünü Getir/Aktif Et" anlamına gelir
            if p_name_lower in ['@option', '@definite', '@tentative', '@connection', '@ooo', '@cs', '@cb', '@pm']:
                exec_params.append(f"{p_name}=-1")
            else:
                exec_params.append(f"{p_name}=0")
        else:
            exec_params.append(f"{p_name}=''")
            
    exec_str = f"EXEC [{proc_name}] {', '.join(exec_params)}"
    cursor.execute(exec_str)

@app.route('/')
def index():
    return render_template('index.html', reports=report_mapping)

@app.route('/export/<report_id>')
def export_excel(report_id):
    start_date_str = request.args.get('start_date')
    end_date_str = request.args.get('end_date')
    
    if not start_date_str or not end_date_str:
        return "Tarih parametreleri eksik", 400
        
    config = report_mapping.get(report_id)
    if not config:
        return "Geçersiz Rapor ID", 404
        
    try:
        start_date = datetime.strptime(start_date_str, '%Y-%m-%d')
        end_date = datetime.strptime(end_date_str, '%Y-%m-%d')
        
        conn = get_connection()
        cursor = conn.cursor()
        
        run_sp_with_defaults(cursor, config['proc'], start_date, end_date)
        
        # Verileri çek
        rows = cursor.fetchall()
        
        if not rows:
             return f"<script>alert('Seçilen tarih aralığında veri bulunamadı.'); window.history.back();</script>", 200
             
        columns = [column[0] for column in cursor.description]
        
        # DataFrame oluştur
        data = []
        for row in rows:
            data.append(list(row))
            
        df = pd.DataFrame(data, columns=columns)
        
        # Sayısal sütunların toplamını alıp en alta ekleme
        numeric_cols = df.select_dtypes(include=['number']).columns
        if not df.empty and len(numeric_cols) > 0:
            total_row = {}
            first_non_numeric = True
            for col in df.columns:
                if col in numeric_cols:
                    total_row[col] = df[col].sum()
                else:
                    if first_non_numeric:
                        total_row[col] = 'TOPLAM'
                        first_non_numeric = False
                    else:
                        total_row[col] = ''
            df_total = pd.DataFrame([total_row])
            df = pd.concat([df, df_total], ignore_index=True)
        
        # Excel çıktısı üret
        output = BytesIO()
        with pd.ExcelWriter(output, engine='openpyxl') as writer:
            df.to_excel(writer, index=False, sheet_name='Rapor')
            
        output.seek(0)
        
        filename = f"{config['name'].replace(' ', '_')}_{start_date_str}_{end_date_str}.xlsx"
        
        return send_file(
            output,
            as_attachment=True,
            download_name=filename,
            mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
        )
        
    except Exception as e:
        return f"Bir hata oluştu: {str(e)}", 500

if __name__ == '__main__':
    print("Python Flask Server baslatiliyor... http://127.0.0.1:5000")
    app.run(host='0.0.0.0', port=5000, debug=True)
