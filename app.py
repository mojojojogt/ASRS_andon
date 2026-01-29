from flask import Flask, render_template, jsonify, request, send_file
from flask_socketio import SocketIO, emit
import threading
import time
import eventlet
import os
eventlet.monkey_patch()

# Genel PLC servisini import et
from plc_service import GenericPLCService
from excel_reader import ExcelConfigReader

app = Flask(__name__)
app.config['SECRET_KEY'] = 'andon_system_secret_key'
socketio = SocketIO(app, async_mode='eventlet', cors_allowed_origins="*")

# PLC servisi
plc_service = None
plc_thread = None
update_callback = None
config_reader = ExcelConfigReader()

# WebSocket bağlantıları için veri cache
clients = []

def setup_update_callback():
    """PLC servisinin veri güncelleme callback'ini ayarla"""
    def on_data_update(data):
        """PLC verileri güncellendiğinde WebSocket ile gönder"""
        socketio.emit('data_update', data, room=clients)
    
    global update_callback
    update_callback = on_data_update

@app.route('/')
def index():
    """Ana sayfa"""
    return render_template('index.html')

@app.route('/dashboard')
def dashboard():
    """Dashboard sayfası"""
    return render_template('dashboard.html')

@app.route('/api/config/sample')
def download_sample_config():
    """Örnek konfigürasyon dosyasını indir"""
    config_reader.save_sample_config()
    return send_file("plc_config_sample.xlsx", as_attachment=True)

@app.route('/api/config/upload', methods=['POST'])
def upload_config():
    """Excel konfigürasyon dosyasını yükle"""
    if 'config_file' not in request.files:
        return jsonify({'success': False, 'message': 'Dosya seçilmedi'})
    
    file = request.files['config_file']
    if file.filename == '':
        return jsonify({'success': False, 'message': 'Dosya seçilmedi'})
    
    if file and file.filename.endswith('.xlsx'):
        filename = "plc_config.xlsx"
        file.save(filename)
        return jsonify({'success': True, 'message': 'Konfigürasyon yüklendi'})
    
    return jsonify({'success': False, 'message': 'Geçersiz dosya formatı'})

@app.route('/api/plc/status')
def plc_status():
    """PLC durumunu döndür"""
    global plc_service
    if plc_service:
        return jsonify({
            'connected': plc_service.is_connected,
            'ip_address': plc_service.ip_address,
            'system_name': plc_service.system_name,
            'data_points_count': len(plc_service.data_points),
            'last_update': plc_service.last_update.isoformat() if plc_service.last_update else None
        })
    return jsonify({'connected': False})

@app.route('/api/plc/connect', methods=['POST'])
def connect_plc():
    """PLC'ye bağlan"""
    global plc_service, plc_thread, update_callback
    
    data = request.get_json()
    if not data:
        return jsonify({'success': False, 'message': 'Geçersiz veri'})
    
    ip_address = data.get('ip', '192.168.0.1')
    rack = data.get('rack', 0)
    slot = data.get('slot', 1)
    config_file = data.get('config_file', 'plc_config.xlsx')
    
    try:
        # Eski servisi durdur
        if plc_service:
            plc_service.stop_polling()
            time.sleep(0.5)
        
        # Yeni servis oluştur
        plc_service = GenericPLCService(
            ip_address=ip_address, 
            rack=rack, 
            slot=slot,
            config_file=config_file
        )
        
        # Konfigürasyonu yükle
        if not plc_service.load_configuration():
            return jsonify({'success': False, 'message': 'Konfigürasyon yüklenemedi'})
        
        # Callback'i ayarla
        if update_callback:
            plc_service.set_update_callback(update_callback)
        
        # Arka planda PLC verilerini çek
        if not plc_thread or not plc_thread.is_alive():
            plc_thread = threading.Thread(target=plc_service.start_polling, daemon=True)
            plc_thread.start()
            time.sleep(1)  # Bağlantı için bekle
        
        if plc_service.is_connected:
            return jsonify({
                'success': True, 
                'message': f'PLC bağlantısı başarılı: {ip_address}',
                'data_points': len(plc_service.data_points),
                'system_name': plc_service.system_name
            })
        else:
            return jsonify({
                'success': False, 
                'message': 'PLC bağlantısı başarısız'
            })
    
    except Exception as e:
        print(f"Bağlantı hatası: {e}")
        return jsonify({'success': False, 'message': str(e)})

@app.route('/api/plc/disconnect', methods=['POST'])
def disconnect_plc():
    """PLC bağlantısını kes"""
    global plc_service
    
    if plc_service:
        plc_service.stop_polling()
        time.sleep(0.5)
        return jsonify({'success': True, 'message': 'PLC bağlantısı kesildi'})
    
    return jsonify({'success': False, 'message': 'PLC servisi çalışmıyor'})

@app.route('/api/plc/data')
def get_plc_data():
    """Anlık PLC verilerini döndür"""
    global plc_service
    if plc_service and plc_service.is_connected:
        return jsonify(plc_service.data_cache)
    
    return jsonify({'error': 'PLC bağlı değil'})

@app.route('/api/config/points')
def get_config_points():
    """Konfigürasyon veri noktalarını döndür"""
    global plc_service
    if plc_service:
        return jsonify(plc_service.data_points)
    
    return jsonify({'error': 'Servis başlatılmadı'})

@socketio.on('connect')
def handle_connect():
    """Yeni WebSocket bağlantısı"""
    clients.append(request.sid)
    print(f"Client connected: {request.sid}")
    
    # Bağlıysa mevcut verileri gönder
    global plc_service
    if plc_service and plc_service.is_connected and plc_service.data_cache:
        emit('plc_status', {
            'status': 'connected', 
            'data': plc_service.data_cache
        })

@socketio.on('disconnect')
def handle_disconnect():
    """WebSocket bağlantısı kesildi"""
    if request.sid in clients:
        clients.remove(request.sid)
    print(f"Client disconnected: {request.sid}")

@socketio.on('request_update')
def handle_update_request():
    """İstemciden güncelleme isteği"""
    global plc_service
    if plc_service and plc_service.is_connected and plc_service.data_cache:
        emit('data_update', plc_service.data_cache)

if __name__ == '__main__':
    print("=" * 50)
    print("GENEL PLC ANDON SİSTEMİ v2.0")
    print("=" * 50)
    
    # Update callback'i ayarla
    setup_update_callback()
    
    print("\n📡 Sistem başlatılıyor...")
    print("🌐 Web Arayüzü: http://localhost:5000")
    print("📊 Dashboard: http://localhost:5000/dashboard")
    print("📥 Örnek konfig: http://localhost:5000/api/config/sample")
    print("🛑 Durdurmak için: Ctrl+C")
    print("\n⚠️  PLC bağlantısı için önce IP adresinizi girin")
    print("=" * 50)
    
    try:
        socketio.run(app, 
                    host='0.0.0.0', 
                    port=5000, 
                    debug=False, 
                    use_reloader=False,
                    allow_unsafe_werkzeug=True)
        
    except KeyboardInterrupt:
        print("\n\n🛑 Sistem durduruluyor...")
        if plc_service:
            plc_service.stop_polling()
        print("✅ Sistem başarıyla durduruldu")
    except Exception as e:
        print(f"\n❌ Hata: {e}")