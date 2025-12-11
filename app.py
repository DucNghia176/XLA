import os
import cv2
import numpy as np
from flask import Flask, render_template, request, jsonify, send_file
from werkzeug.utils import secure_filename
from datetime import datetime, timedelta
import base64
from io import BytesIO
from PIL import Image

from skin_detector import SkinDetector, Method

app = Flask(__name__, template_folder='templates', static_folder='static')
app.config['UPLOAD_FOLDER'] = 'uploads'
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024

os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
# ❌ BỎ: os.makedirs('results', exist_ok=True)

# Lưu ảnh upload hiện tại
uploaded_image = None
uploaded_filename = None

# ✅ CLEANUP CONFIG
MAX_UPLOAD_AGE_HOURS = 24  # Xóa ảnh cũ hơn 24 giờ


def cleanup_old_files(folder, max_age_hours):
    """
    Xóa các file cũ hơn max_age_hours trong thư mục
    
    Args:
        folder: Đường dẫn thư mục
        max_age_hours: Số giờ - file cũ hơn sẽ bị xóa
    """
    if not os.path.exists(folder):
        return
    
    current_time = datetime.now()
    cutoff_time = current_time - timedelta(hours=max_age_hours)
    
    deleted_count = 0
    try:
        for filename in os.listdir(folder):
            filepath = os.path.join(folder, filename)
            
            # Bỏ qua nếu là thư mục
            if os.path.isdir(filepath):
                continue
            
            # Lấy thời gian sửa file
            file_mtime = datetime.fromtimestamp(os.path.getmtime(filepath))
            
            # Nếu file cũ hơn cutoff_time thì xóa
            if file_mtime < cutoff_time:
                try:
                    os.remove(filepath)
                    deleted_count += 1
                    print(f"🗑️ Đã xóa: {filename}")
                except Exception as e:
                    print(f"❌ Lỗi xóa {filename}: {e}")
        
        if deleted_count > 0:
            print(f"✅ Cleanup hoàn tất: Xóa {deleted_count} file cũ từ {folder}")
    except Exception as e:
        print(f"❌ Cleanup error: {e}")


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
        # ✅ Cleanup: Xóa ảnh cũ trước khi upload mới
        cleanup_old_files(app.config['UPLOAD_FOLDER'], MAX_UPLOAD_AGE_HOURS)
        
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
    """Kiểm tra độ giống nhau giữa 2 ảnh - Ngưỡng dễ khớp"""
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
        
        # ========== PHƯƠNG PHÁP 1: So sánh % vùng da ==========
        detector1 = SkinDetector(uploaded_image)
        detector1.find_skin(Method.REGION_BASED)
        uploaded_percentage = detector1.get_skin_percentage()
        
        detector2 = SkinDetector(webcam_image)
        detector2.find_skin(Method.REGION_BASED)
        webcam_percentage = detector2.get_skin_percentage()
        
        percentage_diff = abs(uploaded_percentage - webcam_percentage)
        
        # ========== PHƯƠNG PHÁP 2: So sánh Histogram ==========
        hist1 = cv2.calcHist([uploaded_image], [0, 1, 2], None, [8, 8, 8], 
                              [0, 256, 0, 256, 0, 256])
        hist1 = cv2.normalize(hist1, hist1).flatten()
        
        hist2 = cv2.calcHist([webcam_image], [0, 1, 2], None, [8, 8, 8], 
                              [0, 256, 0, 256, 0, 256])
        hist2 = cv2.normalize(hist2, hist2).flatten()
        
        histogram_similarity = cv2.compareHist(hist1, hist2, cv2.HISTCMP_BHATTACHARYYA)
        histogram_similarity = max(0, 1 - histogram_similarity) * 100
        
        # ========== PHƯƠNG PHÁP 3: So sánh Skin Mask ==========
        detector1_mask = SkinDetector(uploaded_image)
        detector1_mask.find_skin(Method.REGION_BASED)
        mask1 = detector1_mask.image_mask
        
        detector2_mask = SkinDetector(webcam_image)
        detector2_mask.find_skin(Method.REGION_BASED)
        mask2 = detector2_mask.image_mask
        
        intersection = cv2.bitwise_and(mask1, mask2)
        union = cv2.bitwise_or(mask1, mask2)
        
        intersection_pixels = cv2.countNonZero(intersection)
        union_pixels = cv2.countNonZero(union)
        
        iou_similarity = (intersection_pixels / union_pixels * 100) if union_pixels > 0 else 0
        
        # ========== TÍNH ĐIỂM TỔNG HỢP ==========
        weight_percentage = 0.3
        weight_histogram = 0.3
        weight_iou = 0.4
        
        final_similarity = (
            (100 - percentage_diff) * weight_percentage +
            histogram_similarity * weight_histogram +
            iou_similarity * weight_iou
        )
        
        # ✅ NGƯỠNG DỄ KHỚP HƠN:
        # Chỉ cần đạt 1 trong 3 điều kiện (thay vì 2 trong 3)
        check1 = percentage_diff < 35         # ↑ từ 20 → 35 (dễ hơn)
        check2 = histogram_similarity > 45    # ↓ từ 60 → 45 (dễ hơn)
        check3 = iou_similarity > 30          # ↓ từ 50 → 30 (dễ hơn)
        
        # Coi là khớp nếu đạt ít nhất 1 trong 3 điều kiện
        is_similar = sum([check1, check2, check3]) >= 1
        
        print(f"\n📊 SIMILARITY ANALYSIS:")
        print(f"  Method 1 (Percentage): {100 - percentage_diff:.2f}% | Diff: {percentage_diff:.2f}%")
        print(f"    ✓ Check1: {check1} (% diff < 35)")
        print(f"  Method 2 (Histogram): {histogram_similarity:.2f}%")
        print(f"    ✓ Check2: {check2} (histogram > 45%)")
        print(f"  Method 3 (IoU/Mask): {iou_similarity:.2f}%")
        print(f"    ✓ Check3: {check3} (IoU > 30%)")
        print(f"  Final Score: {final_similarity:.2f}%")
        print(f"  Is Similar: {is_similar} (✓ ít nhất 1 trong 3)")
        print()
        
        return jsonify({
            'success': True,
            'similarity': f"{final_similarity:.2f}",
            'is_similar': is_similar,
            'uploaded_pct': f"{uploaded_percentage:.2f}",
            'webcam_pct': f"{webcam_percentage:.2f}",
            'difference': f"{percentage_diff:.2f}",
            'method1_score': f"{100 - percentage_diff:.2f}",
            'method2_score': f"{histogram_similarity:.2f}",
            'method3_score': f"{iou_similarity:.2f}"
        })
    
    except Exception as e:
        print(f"❌ Error: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/download/<image_type>', methods=['POST'])
def download_image(image_type):
    """Download ảnh so sánh - trả về trực tiếp không lưu server"""
    try:
        data = request.json
        image_data = data.get('image')
        
        # Decode base64
        image_bytes = base64.b64decode(image_data.split(',')[1])
        
        # Gửi file trực tiếp cho browser tải về
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"skin_comparison_{image_type}_{timestamp}.png"
        
        return send_file(
            BytesIO(image_bytes),
            mimetype='image/png',
            as_attachment=True,
            download_name=filename
        )
    
    except Exception as e:
        return jsonify({'error': str(e)}), 500


if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5000)