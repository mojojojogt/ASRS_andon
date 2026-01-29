import pandas as pd
import json
from typing import Dict, List, Any
import os

class ExcelConfigReader:
    """Excel'den PLC konfigürasyonunu okuyan sınıf"""
    
    def __init__(self, config_path: str = "plc_config.xlsx"):
        self.config_path = config_path
        self.config_data = {}
        self.data_points = {}
        
    def load_configuration(self):
        """Excel konfigürasyon dosyasını yükle"""
        try:
            # Excel dosyasını oku
            df = pd.read_excel(self.config_path)
            print(f"📄 Excel konfigürasyon dosyası yüklendi: {self.config_path}")
            
            # Konfigürasyonları işle
            self.process_configurations(df)
            return True
            
        except Exception as e:
            print(f"❌ Excel yükleme hatası: {e}")
            return False
    
    def process_configurations(self, df: pd.DataFrame):
        """Excel verilerini işle ve data_points oluştur"""
        
        for _, row in df.iterrows():
            point_id = str(row['Variable_Name']).strip()
            
            # Veri tipi kontrolü
            data_type = str(row['Data_Type']).lower().strip()
            
            # Byte offset'ini integer'a çevir
            try:
                byte_offset = int(row['Byte_Offset'])
            except:
                print(f"⚠️ Geçersiz byte offset: {row['Byte_Offset']} - {point_id}")
                continue
            
            # Config oluştur
            config = {
                "db": int(row['DB_Number']),
                "byte": byte_offset,
                "type": data_type,
                "description": str(row.get('Description', '')),
                "min": row.get('Min_Value', 0),
                "max": row.get('Max_Value', 100),
                "alarm_threshold": row.get('Alarm_Threshold', None),
                "unit": str(row.get('Unit', ''))
            }
            
            # Bool tipi için bit offset ekle
            if data_type == "bool":
                config["bit"] = int(row.get('Bit_Offset', 0))
            
            self.data_points[point_id] = config
        
        print(f"✅ {len(self.data_points)} veri noktası yüklendi")
    
    def get_data_points(self) -> Dict[str, Any]:
        """Yüklenen data points'i döndür"""
        return self.data_points
    
    
    def save_sample_config(self):
        """Örnek konfigürasyon dosyası oluştur"""
        sample_data = {
            'DB_Number': [10, 10, 10, 11, 11, 20, 20, 20],
            'Byte_Offset': [0, 2, 4, 0, 2, 0, 1, 2],
            'Bit_Offset': [0, 0, 0, 0, 0, 0, 0, 0],
            'Data_Type': ['int', 'int', 'int', 'int', 'int', 'int', 'int', 'int'],
            'Variable_Name': ['total_capacity', 'current_stock', 'empty_slots', 
                             'daily_inbound', 'daily_outbound', 'stacker_1_status',
                             'stacker_1_task', 'stacker_1_location_x'],
            'Description': ['Toplam kapasite', 'Mevcut stok', 'Boş slotlar',
                           'Günlük giriş', 'Günlük çıkış', 'Stacker 1 durumu',
                           'Stacker 1 görevi', 'Stacker 1 X konumu'],
            'Min_Value': [0, 0, 0, 0, 0, 0, 0, 0],
            'Max_Value': [256, 256, 256, 1000, 1000, 3, 3, 16],
            'Alarm_Threshold': [230, 230, 10, 800, 800, None, None, None],
            'Unit': ['adet', 'adet', 'adet', 'adet', 'adet', 'durum', 'görev', 'pozisyon']
        }
        
        
        df = pd.DataFrame(sample_data)
        df.to_excel("plc_config_sample.xlsx", index=False)
        print("✅ Örnek konfigürasyon dosyası oluşturuldu: plc_config_sample.xlsx")