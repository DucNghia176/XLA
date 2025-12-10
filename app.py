import os
import cv2
import numpy as np
from flask import Flask, render_template, request, jsonify, send_file
from werkzeug.utils import secure_filename
from datetime import datetime
import base64
from io import BytesIO
from PIL import Image

from skin_detector import SkinDetector, Method

app = Flask(__name__, template_folder='templates', static_folder='static')
app.config['UPLOAD_FOLDER'] = 'uploads'
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024

os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
os.makedirs('results', exist_ok=True)

# Lưu ảnh upload hiện tại
uploaded_image = None
uploaded_filename = None


def cv_to_base64(cv_image):
    """Convert OpenCV image to base64 string"""
    if cv_image is None:
        return None
    
    if len(cv_image.shape) == 3 and cv_image.shape[2] == 3:
        rgb_image = cv2.cvtColor(cv_image, cv2.COLOR_BGR2RGB)
    else:
        rgb_image = cv_image
    
    pil_image = Image.fromarray(rgb_image)
    
    buffer = BytesIO()
    pil_image.save(buffer, format='PNG')
    buffer.seek(0)
    img_base64 = base64.b64encode(buffer.getvalue()).decode()
    
    return f"data:image/png;base64,{img_base64}"


@app.route('/')
def index():
    """Trang chính"""
    return render_template('index.html')


@app.route('/upload', methods=['POST'])
def upload_file():
    """Upload ảnh để so sánh"""
    global uploaded_image, uploaded_filename
    
    try:
        if 'file' not in request.files:
            return jsonify({'error': 'Không có file'}), 400
        
        file = request.files['file']
        if file.filename == '':
            return jsonify({'error': 'Không chọn file'}), 400
        
        # Lưu file
        filename = secure_filename(file.filename)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_")
        filename = timestamp + filename
        filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
        file.save(filepath)
        
        # Đọc ảnh
        image = cv2.imread(filepath)
        if image is None:
            return jsonify({'error': 'Không thể đọc file ảnh'}), 400
        
        # Resize nếu quá lớn
        h, w = image.shape[:2]
        if w > 800 or h > 600:
            scale = min(800/w, 600/h)
            image = cv2.resize(image, (int(w*scale), int(h*scale)))
        
        # Xử lý skin detection
        detector = SkinDetector(image)
        result = detector.find_skin(Method.REGION_BASED)
        info = detector.get_results()
        
        # Lưu vào global
        uploaded_image = image
        uploaded_filename = filename
        
        response = {
            'success': True,
            'image': cv_to_base64(image),
            'result': cv_to_base64(result),
            'percentage': f"{info['percentage']:.2f}",
            'time': f"{info['time']*1000:.2f}"
        }
        
        return jsonify(response)
    
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/webcam/capture', methods=['POST'])
def webcam_capture():
    """Capture frame từ webcam"""
    try:
        data = request.json
        image_data = data.get('image')
        
        # Decode base64
        image_bytes = base64.b64decode(image_data.split(',')[1])
        nparr = np.frombuffer(image_bytes, np.uint8)
        image = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
        
        if image is None:
            return jsonify({'error': 'Invalid image'}), 400
        
        # Resize
        image = cv2.resize(image, (640, 480))
        
        # Xử lý skin detection
        detector = SkinDetector(image)
        result = detector.find_skin(Method.REGION_BASED)
        info = detector.get_results()
        
        return jsonify({
            'success': True,
            'image': cv_to_base64(image),
            'result': cv_to_base64(result),
            'percentage': f"{info['percentage']:.2f}",
            'time': f"{info['time']*1000:.2f}"
        })
    
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/compare', methods=['POST'])
def compare_images():
    """So sánh 2 ảnh: upload vs webcam"""
    global uploaded_image
    
    try:
        if uploaded_image is None:
            return jsonify({'error': 'Chưa upload ảnh'}), 400
        
        data = request.json
        image_data = data.get('image')
        
        # Decode webcam frame
        image_bytes = base64.b64decode(image_data.split(',')[1])
        nparr = np.frombuffer(image_bytes, np.uint8)
        webcam_image = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
        
        if webcam_image is None:
            return jsonify({'error': 'Invalid image'}), 400
        
        # Resize webcam image để match uploaded
        h, w = uploaded_image.shape[:2]
        webcam_image = cv2.resize(webcam_image, (w, h))
        
        # Xử lý cả 2 ảnh
        detector1 = SkinDetector(uploaded_image)
        result1 = detector1.find_skin(Method.REGION_BASED)
        info1 = detector1.get_results()
        
        detector2 = SkinDetector(webcam_image)
        result2 = detector2.find_skin(Method.REGION_BASED)
        info2 = detector2.get_results()
        
        # Tạo ảnh so sánh side-by-side
        comparison = np.hstack([result1, result2])
        
        return jsonify({
            'success': True,
            'uploaded_original': cv_to_base64(uploaded_image),
            'uploaded_result': cv_to_base64(result1),
            'webcam_original': cv_to_base64(webcam_image),
            'webcam_result': cv_to_base64(result2),
            'comparison': cv_to_base64(comparison),
            'uploaded_percentage': f"{info1['percentage']:.2f}",
            'uploaded_time': f"{info1['time']*1000:.2f}",
            'webcam_percentage': f"{info2['percentage']:.2f}",
            'webcam_time': f"{info2['time']*1000:.2f}"
        })
    
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/compare_methods_upload', methods=['POST'])
def compare_methods_upload():
    """So sánh 3 phương pháp trên ảnh tải lên"""
    global uploaded_image
    
    try:
        if uploaded_image is None:
            return jsonify({'error': 'Chưa upload ảnh'}), 400
        
        # So sánh 3 phương pháp
        results = []
        methods = [
            ('Region-Based', Method.REGION_BASED),
            ('HSV Only', Method.HSV_ONLY),
            ('YCbCr Only', Method.YCBCR_ONLY)
        ]
        
        for name, method in methods:
            detector = SkinDetector(uploaded_image)
            result = detector.find_skin(method)
            info = detector.get_results()
            
            results.append({
                'name': name,
                'result': cv_to_base64(result),
                'percentage': f"{info['percentage']:.2f}",
                'time': f"{info['time']*1000:.2f}"
            })
        
        return jsonify({
            'success': True,
            'results': results
        })
    
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/check_similarity', methods=['POST'])
def check_similarity():
    """Kiểm tra độ giống nhau giữa 2 ảnh dựa trên % vùng da"""
    global uploaded_image
    
    try:
        if uploaded_image is None:
            return jsonify({'error': 'Chưa upload ảnh'}), 400
        
        data = request.json
        image_data = data.get('image')
        
        # Decode webcam frame
        image_bytes = base64.b64decode(image_data.split(',')[1])
        nparr = np.frombuffer(image_bytes, np.uint8)
        webcam_image = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
        
        if webcam_image is None:
            return jsonify({'error': 'Invalid image'}), 400
        
        # Resize webcam to match uploaded
        h, w = uploaded_image.shape[:2]
        webcam_image = cv2.resize(webcam_image, (w, h))
        
        # ✅ CÁCH MỚI: So sánh % vùng da được phát hiện
        detector1 = SkinDetector(uploaded_image)
        detector1.find_skin(Method.REGION_BASED)
        uploaded_percentage = detector1.get_skin_percentage()
        
        detector2 = SkinDetector(webcam_image)
        detector2.find_skin(Method.REGION_BASED)
        webcam_percentage = detector2.get_skin_percentage()
        
        # Tính chênh lệch phần trăm (0-100)
        difference = abs(uploaded_percentage - webcam_percentage)
        
        # Nếu chênh lệch < 25% → coi là giống nhau
        # Ví dụ: 44% và 20% có chênh lệch 24% → Still similar!
        threshold_difference = 25
        is_similar = difference < threshold_difference
        
        # Tính similarity score (0-100%)
        similarity_score = max(0, 100 - difference)
        
        return jsonify({
            'success': True,
            'similarity': f"{similarity_score:.2f}",
            'is_similar': is_similar,
            'uploaded_pct': f"{uploaded_percentage:.2f}",
            'webcam_pct': f"{webcam_percentage:.2f}",
            'difference': f"{difference:.2f}"
        })
    
    except Exception as e:
        return jsonify({'error': str(e)}), 500
    
@app.route('/download/<image_type>', methods=['POST'])
def download_image(image_type):
    """Download ảnh so sánh"""
    try:
        data = request.json
        image_data = data.get('image')
        
        # Decode
        image_bytes = base64.b64decode(image_data.split(',')[1])
        
        # Tạo file
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"skin_compare_{image_type}_{timestamp}.png"
        filepath = os.path.join('results', filename)
        
        with open(filepath, 'wb') as f:
            f.write(image_bytes)
        
        return send_file(filepath, as_attachment=True, download_name=filename)
    
    except Exception as e:
        return jsonify({'error': str(e)}), 500


if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5000)