import snap7
import threading
import time
from datetime import datetime
from typing import Dict, Any, Optional, Callable
import json
from excel_reader import ExcelConfigReader  # Yeni import

class GenericPLCService:
    """Excel konfigürasyonlu genel PLC servisi"""
    
    def __init__(self, ip_address="192.168.0.1", rack=0, slot=1, 
                 config_file="plc_config.xlsx"):
        self.ip_address = ip_address
        self.rack = rack
        self.slot = slot
        self.config_file = config_file
        
        self.plc = snap7.client.Client()
        self.is_connected = False
        self.polling_active = False
        self.polling_interval = 2.0
        self.data_cache = {}
        self.last_update = None
        self.lock = threading.Lock()
        self.update_callback = None
        
        # Excel reader
        self.config_reader = ExcelConfigReader(config_file)
        self.data_points = {}
        
        # Sistem bilgileri
        self.system_name = "Generic PLC System"
        self.system_type = "Siemens S7"
        
        # Bağlantıyı hemen açma (kullanıcı tetiklesin)
    
    def load_configuration(self) -> bool:
        """Excel konfigürasyonunu yükle"""
        success = self.config_reader.load_configuration()
        if success:
            self.data_points = self.config_reader.get_data_points()
            print(f"✅ {len(self.data_points)} veri noktası konfigüre edildi")
        return success
    
    def set_update_callback(self, callback: Callable):
        """Veri güncelleme callback'ini ayarla"""
        self.update_callback = callback
    
    def connect(self) -> bool:
        """PLC'ye bağlan"""
        try:
            print(f"🔌 PLC'ye bağlanılıyor: {self.ip_address} (Rack: {self.rack}, Slot: {self.slot})")
            self.plc.connect(self.ip_address, self.rack, self.slot)
            self.is_connected = True
            print(f"✅ PLC bağlantısı başarılı: {self.ip_address}")
            return True
        except Exception as e:
            print(f"❌ PLC bağlantı hatası: {e}")
            self.is_connected = False
            return False
    
    def disconnect(self):
        """PLC bağlantısını kes"""
        try:
            self.plc.disconnect()
            self.is_connected = False
            print("🔌 PLC bağlantısı kesildi")
        except Exception as e:
            print(f"Bağlantı kesme hatası: {e}")
    
    def read_value(self, point_config: Dict[str, Any]):
        """PLC'den değer oku"""
        try:
            db_num = point_config["db"]
            byte_offset = point_config["byte"]
            value_type = point_config.get("type", "int").lower()
            
            if value_type == "bool":
                bit_offset = point_config.get("bit", 0)
                data = self.plc.db_read(db_num, byte_offset, 1)
                value = snap7.util.get_bool(data, 0, bit_offset)
                return bool(value)
            
            elif value_type == "real":
                data = self.plc.db_read(db_num, byte_offset, 4)
                value = snap7.util.get_real(data, 0)
                return round(value, 2)
            
            elif value_type == "int":
                data = self.plc.db_read(db_num, byte_offset, 2)
                value = snap7.util.get_int(data, 0)
                return value
            
            elif value_type == "dint":
                data = self.plc.db_read(db_num, byte_offset, 4)
                value = snap7.util.get_dint(data, 0)
                return value
            
            elif value_type == "word":
                data = self.plc.db_read(db_num, byte_offset, 2)
                value = snap7.util.get_word(data, 0)
                return value
            
            elif value_type == "byte":
                data = self.plc.db_read(db_num, byte_offset, 1)
                value = snap7.util.get_byte(data, 0)
                return value
            
            else:
                return point_config.get("default", 0)
                
        except Exception as e:
            print(f"📖 Okuma hatası {point_config.get('description', '')}: {e}")
            return point_config.get("default", 0)
    
    def check_alarms(self, data: Dict[str, Any]) -> list:
        """Alarm kontrolü - Excel'deki threshold'lara göre"""
        alarms = []
        timestamp = datetime.now().strftime("%H:%M:%S")
        
        for point_id, config in self.data_points.items():
            value = data.get(point_id)
            threshold = config.get("alarm_threshold")
            description = config.get("description", point_id)
            
            if threshold is not None and value is not None:
                try:
                    threshold = float(threshold)
                    value_float = float(value)
                    
                    if value_float >= threshold:
                        alarms.append({
                            "type": "high",
                            "level": "warning",
                            "message": f"⚠️ {description} YÜKSEK: {value}",
                            "parameter": point_id,
                            "value": value,
                            "timestamp": timestamp,
                            "threshold": threshold
                        })
                except:
                    continue
        
        return alarms
    
    def calculate_derived_values(self, raw_data: Dict[str, Any]) -> Dict[str, Any]:
        """Hesaplanan değerler - Excel'deki formüllere göre"""
        calculated = {}
        
        # Örnek hesaplamalar - Bunları Excel'den de okuyabiliriz
        # occupancy_percentage
        total_capacity = raw_data.get('total_capacity', 1)
        current_stock = raw_data.get('current_stock', 0)
        if total_capacity > 0:
            calculated['occupancy_percentage'] = round((current_stock / total_capacity) * 100, 1)
        else:
            calculated['occupancy_percentage'] = 0
        
        return calculated
    
    def poll_plc_data(self):
        """PLC verilerini sürekli oku"""
        print(f"🔃 PLC veri çekme başlatıldı")
        
        while self.polling_active:
            try:
                if not self.is_connected:
                    if not self.connect():
                        time.sleep(5)
                        continue
                
                with self.lock:
                    current_data = {}
                    
                    # Tüm veri noktalarını oku
                    for point_id, config in self.data_points.items():
                        value = self.read_value(config)
                        current_data[point_id] = value
                    
                    # Hesaplanan değerler
                    calculated = self.calculate_derived_values(current_data)
                    
                    # Alarm kontrolü
                    alarms = self.check_alarms(current_data)
                    
                    # Tarih ve saat
                    now = datetime.now()
                    timestamp = now.strftime("%H:%M:%S")
                    date = now.strftime("%Y-%m-%d")
                    
                    # Veri setini oluştur
                    self.data_cache = {
                        "timestamp": timestamp,
                        "date": date,
                        "raw_data": current_data,
                        "calculated_values": calculated,
                        "alarms": alarms,
                        "alarm_count": len(alarms),
                        "connection_status": "connected",
                        "system_info": {
                            "name": self.system_name,
                            "type": self.system_type,
                            "ip": self.ip_address
                        }
                    }
                    
                    self.last_update = now
                    
                    # Callback ile WebSocket'e gönder
                    if self.update_callback:
                        self.update_callback(self.data_cache)
                    
            except Exception as e:
                print(f"\n❌ Polling hatası: {e}")
                self.data_cache = {
                    "error": str(e),
                    "connection_status": "error",
                    "timestamp": datetime.now().strftime("%H:%M:%S")
                }
            
            time.sleep(self.polling_interval)
    
    def start_polling(self):
        """Polling'i başlat"""
        if not self.is_connected:
            self.connect()
        
        if self.is_connected:
            self.polling_active = True
            self.poll_plc_data()
    
    def stop_polling(self):
        """Polling'i durdur"""
        self.polling_active = False
        time.sleep(self.polling_interval * 2)
        self.disconnect()
    
    def get_current_data(self):
        """Anlık verileri döndür"""
        with self.lock:
            return self.data_cache.copy() if self.data_cache else {}