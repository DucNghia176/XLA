// ==================== MODAL FUNCTIONS ====================
function showMatchModal(uploadedPct, webcamPct, difference) {
    document.getElementById('matchWebcamPct').textContent = webcamPct + '%';
    document.getElementById('matchUploadedPct').textContent = uploadedPct + '%';
    document.getElementById('matchDifference').textContent = difference + '%';

    const modal = document.getElementById('matchModal');
    modal.classList.add('show');

    setTimeout(() => {
        closeMatchModal();
    }, 5000);
}

function closeMatchModal() {
    const modal = document.getElementById('matchModal');
    modal.classList.remove('show');
}

// ==================== TAB SWITCHING ====================
document.querySelectorAll('.tab-btn').forEach(btn => {
    btn.addEventListener('click', (e) => {
        const tabName = e.target.dataset.tab;
        const tabContainer = e.target.closest('.card');

        tabContainer.querySelectorAll('.tab-btn').forEach(b => b.classList.remove('active'));
        tabContainer.querySelectorAll('.tab-content').forEach(t => t.classList.remove('active'));

        e.target.classList.add('active');
        const tabId = tabName + '-tab';
        document.getElementById(tabId).classList.add('active');

        if (tabName === 'methods' && window.uploadedData) {
            loadMethodsComparison();
        }
    });
});

function loadMethodsComparison() {
    if (!window.uploadedData) {
        showAlert('⚠️ Chưa tải ảnh lên', 'error');
        return;
    }

    fetch('/compare_methods_upload', {
        method: 'POST',
        headers: {
            'Content-Type': 'application/json'
        }
    })
        .then(r => r.json())
        .then(data => {
            if (data.success) {
                for (let i = 0; i < 3; i++) {
                    const result = data.results[i];
                    document.getElementById('methodResult' + (i + 1)).innerHTML =
                        `<img src="${result.result}" alt="${result.name}">`;
                    document.getElementById('methodPct' + (i + 1)).textContent = result.percentage;
                    document.getElementById('methodTime' + (i + 1)).textContent = result.time;
                }
                document.getElementById('methodsContent').style.display = 'block';
            }
        })
        .catch(e => {
            showAlert('❌ Lỗi: ' + e, 'error');
            console.error('Methods comparison error:', e);
        });
}

// ==================== UPLOAD HANDLING ====================
const uploadArea = document.getElementById('uploadArea');
const fileInput = document.getElementById('fileInput');
const uploadedImageContainer = document.getElementById('uploadedImageContainer');
const btnChangeImage = document.getElementById('btnChangeImage');
const compareSection = document.getElementById('compareSection');

uploadArea.addEventListener('click', () => fileInput.click());

uploadArea.addEventListener('dragover', (e) => {
    e.preventDefault();
    uploadArea.classList.add('dragover');
});

uploadArea.addEventListener('dragleave', () => {
    uploadArea.classList.remove('dragover');
});

uploadArea.addEventListener('drop', (e) => {
    e.preventDefault();
    uploadArea.classList.remove('dragover');
    const files = e.dataTransfer.files;
    if (files.length > 0) {
        fileInput.files = files;
        uploadFile();
    }
});

fileInput.addEventListener('change', uploadFile);
btnChangeImage.addEventListener('click', () => {
    fileInput.click();
});

function uploadFile() {
    const file = fileInput.files[0];
    if (!file) return;

    const formData = new FormData();
    formData.append('file', file);

    showAlert('⏳ Đang tải ảnh...', 'info');

    fetch('/upload', {
        method: 'POST',
        body: formData
    })
        .then(r => r.json())
        .then(data => {
            if (data.success) {
                // Ẩn upload area, hiển thị ảnh đã tải
                uploadArea.style.display = 'none';
                uploadedImageContainer.style.display = 'block';
                document.getElementById('uploadedImagePreview').innerHTML =
                    `<img src="${data.image}" alt="Uploaded">`;

                // Hiển thị comparison content
                document.getElementById('comparisonContent').style.display = 'block';
                document.getElementById('uploadedResult').innerHTML =
                    `<img src="${data.result}" alt="Uploaded">`;
                document.getElementById('uploadedPct').textContent = data.percentage + '%';
                document.getElementById('uploadedTime').textContent = data.time + 'ms';

                // Lưu data
                window.uploadedData = data;

                // Kiểm tra nếu có webcam frame thì hiển thị nút compare
                checkShowCompareButton();

                showAlert('✓ Ảnh tải lên thành công! Bây giờ bật webcam để so sánh.', 'success');
            } else {
                showAlert('❌ ' + data.error, 'error');
            }
        })
        .catch(e => showAlert('❌ Lỗi: ' + e, 'error'));
}

// ==================== WEBCAM HANDLING ====================
const btnWebcam = document.getElementById('btnWebcam');
const btnStopWebcam = document.getElementById('btnStopWebcam');
const btnCompareImages = document.getElementById('btnCompareImages');
const videoElement = document.getElementById('videoElement');
const canvas = document.getElementById('canvas');
const cameraContainer = document.getElementById('cameraContainer');

let webcamActive = false;
let cameraStream = null;
let processingInterval = null;

btnWebcam.addEventListener('click', startWebcam);
btnStopWebcam.addEventListener('click', stopWebcam);
btnCompareImages.addEventListener('click', compareUploadedWithWebcam);

function startWebcam() {
    navigator.mediaDevices.getUserMedia({
        video: {
            width: { ideal: 1280 },
            height: { ideal: 720 }
        }
    })
        .then(stream => {
            cameraStream = stream;
            videoElement.srcObject = stream;

            const onLoadedMetadata = () => {
                console.log('Video metadata loaded');
                videoElement.play()
                    .then(() => {
                        btnWebcam.style.display = 'none';
                        btnStopWebcam.style.display = 'block';
                        cameraContainer.style.display = 'block';
                        webcamActive = true;

                        setTimeout(() => {
                            processWebcamRealTime();
                        }, 800);

                        showAlert('✓ Webcam bật thành công! Xử lý real-time...', 'success');
                    })
                    .catch(err => {
                        showAlert('❌ Lỗi: ' + err.message, 'error');
                    });
            };

            if (videoElement.readyState >= 1) {
                onLoadedMetadata();
            } else {
                videoElement.addEventListener('loadedmetadata', onLoadedMetadata, { once: true });
            }
        })
        .catch(err => {
            showAlert('❌ Không thể truy cập webcam: ' + err.message, 'error');
        });
}

function stopWebcam() {
    if (cameraStream) {
        cameraStream.getTracks().forEach(track => track.stop());
    }

    btnWebcam.style.display = 'block';
    btnStopWebcam.style.display = 'none';
    cameraContainer.style.display = 'none';
    webcamActive = false;

    if (processingInterval) {
        clearInterval(processingInterval);
    }

    showAlert('✓ Đã tắt webcam', 'success');
}

function processWebcamRealTime() {
    if (!webcamActive) return;

    if (videoElement.readyState === videoElement.HAVE_ENOUGH_DATA &&
        videoElement.videoWidth > 0 &&
        videoElement.videoHeight > 0) {

        try {
            canvas.width = videoElement.videoWidth;
            canvas.height = videoElement.videoHeight;

            const ctx = canvas.getContext('2d');
            ctx.drawImage(videoElement, 0, 0);
            const imageData = canvas.toDataURL('image/jpeg', 0.9);

            window.webcamFrame = imageData;

            fetch('/webcam/capture', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json'
                },
                body: JSON.stringify({
                    image: imageData
                })
            })
                .then(r => r.json())
                .then(data => {
                    if (data.success) {
                        document.getElementById('webcamResult').innerHTML =
                            `<img src="${data.result}" alt="Webcam">`;
                        document.getElementById('webcamPct').textContent = data.percentage + '%';
                        document.getElementById('webcamTime').textContent = data.time + 'ms';

                        // Kiểm tra nút compare
                        checkShowCompareButton();
                        checkImageSimilarity(imageData);
                    }
                })
                .catch(e => console.error('Error:', e));
        } catch (e) {
            console.error('Canvas error:', e);
        }
    }

    processingInterval = setTimeout(processWebcamRealTime, 150);
}

function checkShowCompareButton() {
    const uploadedResult = document.querySelector('#uploadedResult img');
    const webcamResult = document.querySelector('#webcamResult img');

    if (uploadedResult && webcamResult) {
        compareSection.style.display = 'block';
    }
}

// ==================== COMPARE IMAGES ====================
function compareUploadedWithWebcam() {
    if (!window.uploadedData || !window.webcamFrame) {
        showAlert('⚠️ Chưa có đủ ảnh để so sánh', 'error');
        return;
    }

    showAlert('⏳ Đang so sánh...', 'info');

    fetch('/compare', {
        method: 'POST',
        headers: {
            'Content-Type': 'application/json'
        },
        body: JSON.stringify({
            image: window.webcamFrame
        })
    })
        .then(r => r.json())
        .then(data => {
            if (data.success) {
                showAlert('✓ So sánh hoàn tất!', 'success');
            } else {
                showAlert('❌ ' + data.error, 'error');
            }
        })
        .catch(e => showAlert('❌ Lỗi: ' + e, 'error'));
}

// ==================== SIMILARITY CHECK ====================
function checkImageSimilarity(imageData) {
    if (!window.uploadedData) return;

    fetch('/check_similarity', {
        method: 'POST',
        headers: {
            'Content-Type': 'application/json'
        },
        body: JSON.stringify({
            image: imageData
        })
    })
        .then(r => r.json())
        .then(data => {
            if (data.success) {
                console.log(`📊 Similarity Check:`);
                console.log(`  Uploaded: ${data.uploaded_pct}% | Webcam: ${data.webcam_pct}%`);
                console.log(`  Difference: ${data.difference}% | Score: ${data.similarity}%`);
                console.log(`  Is Similar: ${data.is_similar}`);

                // ✅ HIỂN THỊ MODAL & DOWNLOAD khi khớp
                if (data.is_similar && !window.similarityAlertShown) {
                    window.similarityAlertShown = true;

                    // Hiển thị modal
                    showMatchModal(
                        parseFloat(data.uploaded_pct),
                        parseFloat(data.webcam_pct),
                        parseFloat(data.difference)
                    );

                    // Bật nút download
                    document.getElementById('btnDownloadComparison').style.display = 'block';
                    document.getElementById('notMatchedMsg').style.display = 'none';

                    // Hiển thị ảnh khớp trong tab phương pháp
                    window.matchedImageData = {
                        webcam_pct: data.webcam_pct,
                        uploaded_pct: data.uploaded_pct,
                        difference: data.difference,
                        imageData: imageData
                    };

                    showAlert(`✅ Ảnh khớp! Chênh lệch: ${data.difference}%`, 'success');
                    console.log('✓ ALERT SHOWN - Images match!');

                    setTimeout(() => {
                        window.similarityAlertShown = false;
                    }, 3000);
                }
            }
        })
        .catch(e => console.error('Similarity check error:', e));
}

// ==================== UPDATE METHODS COMPARISON ====================
// Cập nhật loadMethodsComparison để hiển thị ảnh khớp
const originalLoadMethodsComparison = loadMethodsComparison;
loadMethodsComparison = function () {
    if (!window.uploadedData) {
        showAlert('⚠️ Chưa tải ảnh lên', 'error');
        return;
    }

    fetch('/compare_methods_upload', {
        method: 'POST',
        headers: {
            'Content-Type': 'application/json'
        }
    })
        .then(r => r.json())
        .then(data => {
            if (data.success) {
                for (let i = 0; i < 3; i++) {
                    const result = data.results[i];
                    document.getElementById('methodResult' + (i + 1)).innerHTML =
                        `<img src="${result.result}" alt="${result.name}">`;
                    document.getElementById('methodPct' + (i + 1)).textContent = result.percentage;
                    document.getElementById('methodTime' + (i + 1)).textContent = result.time;
                }

                // Hiển thị ảnh khớp nếu có
                if (window.matchedImageData) {
                    document.getElementById('matchedImageSection').style.display = 'block';

                    // Gửi request để lấy ảnh đã xử lý của ảnh khớp
                    fetch('/webcam/capture', {
                        method: 'POST',
                        headers: {
                            'Content-Type': 'application/json'
                        },
                        body: JSON.stringify({
                            image: window.matchedImageData.imageData
                        })
                    })
                        .then(r => r.json())
                        .then(matchData => {
                            if (matchData.success) {
                                document.getElementById('matchedImageResult').innerHTML =
                                    `<img src="${matchData.result}" alt="Matched">`;
                                document.getElementById('matchedImagePct').textContent =
                                    window.matchedImageData.webcam_pct + '%';
                                document.getElementById('matchedImageTime').textContent =
                                    matchData.time;
                                document.getElementById('matchedImageDiff').textContent =
                                    window.matchedImageData.difference + '%';
                            }
                        });
                }

                document.getElementById('methodsContent').style.display = 'block';
            }
        })
        .catch(e => {
            showAlert('❌ Lỗi: ' + e, 'error');
            console.error('Methods comparison error:', e);
        });
};

// ==================== DOWNLOAD ====================
document.getElementById('btnDownloadComparison').addEventListener('click', () => {
    if (!window.webcamFrame) {
        showAlert('⚠️ Chưa capture từ webcam', 'error');
        return;
    }

    const canvas2 = document.createElement('canvas');
    const img1 = document.querySelector('#uploadedResult img');
    const img2 = document.querySelector('#webcamResult img');

    if (!img1 || !img2) {
        showAlert('⚠️ Chưa có cả 2 ảnh để so sánh', 'error');
        return;
    }

    Promise.all([
        new Promise(resolve => {
            const image = new Image();
            image.onload = () => resolve(image);
            image.src = img1.src;
        }),
        new Promise(resolve => {
            const image = new Image();
            image.onload = () => resolve(image);
            image.src = img2.src;
        })
    ]).then(([image1, image2]) => {
        canvas2.width = image1.width + image2.width;
        canvas2.height = Math.max(image1.height, image2.height);

        const ctx = canvas2.getContext('2d');
        ctx.drawImage(image1, 0, 0);
        ctx.drawImage(image2, image1.width, 0);

        const link = document.createElement('a');
        const timestamp = new Date().toISOString().replace(/[:.]/g, '-').slice(0, -5);
        link.href = canvas2.toDataURL('image/png');
        link.download = `skin_comparison_${timestamp}.png`;
        link.click();

        showAlert('✓ Đã tải ảnh so sánh!', 'success');
    });
});

// ==================== UTILITIES ====================
function showAlert(msg, type) {
    const alert = document.getElementById('alert');
    alert.textContent = msg;
    alert.className = `alert alert-${type} active`;
    setTimeout(() => alert.classList.remove('active'), 5000);
}

function showLoading(elemId, show) {
    const elem = document.getElementById(elemId);
    if (show) {
        elem.style.display = 'none';
        const loading = elem.previousElementSibling;
        if (loading && loading.classList.contains('loading')) {
            loading.classList.add('active');
        }
    } else {
        const loading = elem.previousElementSibling;
        if (loading && loading.classList.contains('loading')) {
            loading.classList.remove('active');
        }
        elem.style.display = 'block';
    }
}