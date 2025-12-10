"""
skin_detector.py - Module xử lý ảnh phát hiện da
Chứa các lớp và hàm xử lý ảnh
"""

import numpy as np
import cv2
import time
from enum import Enum, auto


class Method(Enum):
    """Các phương pháp xử lý ảnh để phát hiện da"""
    REGION_BASED = auto()
    HSV_ONLY = auto()
    YCBCR_ONLY = auto()


class SkinDetector:
    """
    Lớp phát hiện da sử dụng phân đoạn màu và thuật toán Watershed
    """

    def __init__(self, image) -> None:
        """
        Khởi tạo SkinDetector
        Args:
            image: Ảnh đầu vào (numpy array)
        """
        self.image = image.copy() if image is not None else None
        self.image_mask = None
        self.skin = None
        self.processing_time = 0
        self.skin_percentage = 0

    def find_skin(self, method=Method.REGION_BASED):
        """
        Phát hiện vùng da trong ảnh
        
        Args:
            method: Phương pháp xử lý
        
        Returns:
            Ảnh kết quả sau khi xử lý
        """
        if self.image is None:
            return None
            
        start_time = time.time()
        
        if method == Method.REGION_BASED:
            self.__color_segmentation()
            result = self.__region_based_segmentation()
        elif method == Method.HSV_ONLY:
            result = self.__hsv_segmentation()
        elif method == Method.YCBCR_ONLY:
            result = self.__ycbcr_segmentation()
        else:
            result = None
        
        self.processing_time = time.time() - start_time
        self.__calculate_skin_percentage()
        return result

    def __color_segmentation(self) -> None:
        """Áp dụng ngưỡng trên ảnh HSV và YCbCr với phạm vi mở rộng"""
        HSV_image = cv2.cvtColor(self.image, cv2.COLOR_BGR2HSV)
        YCbCr_image = cv2.cvtColor(self.image, cv2.COLOR_BGR2YCR_CB)

        # Mở rộng phạm vi HSV để bao gồm nhiều tông da
        # H: 0-35 (từ đỏ nhạt đến cam), S: 20-255 (độ bão hòa), V: 70-255 (độ sáng)
        lower_HSV = np.array([0, 20, 70], dtype="uint8")
        upper_HSV = np.array([35, 255, 255], dtype="uint8")

        # Cải thiện YCbCr cho nhiều tông da hơn
        lower_YCbCr = np.array((0, 133, 77), dtype="uint8")
        upper_YCbCr = np.array((255, 173, 127), dtype="uint8")

        mask_YCbCr = cv2.inRange(YCbCr_image, lower_YCbCr, upper_YCbCr)
        mask_HSV = cv2.inRange(HSV_image, lower_HSV, upper_HSV)

        self.skin_mask = cv2.add(mask_HSV, mask_YCbCr)
        
        # Thêm morphological operations để cải thiện
        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
        self.skin_mask = cv2.morphologyEx(self.skin_mask, cv2.MORPH_CLOSE, kernel)
        self.skin_mask = cv2.morphologyEx(self.skin_mask, cv2.MORPH_OPEN, kernel)

    def __hsv_segmentation(self):
        """Phát hiện da sử dụng HSV"""
        HSV_image = cv2.cvtColor(self.image, cv2.COLOR_BGR2HSV)
        lower_HSV = np.array([0, 20, 70], dtype="uint8")
        upper_HSV = np.array([35, 255, 255], dtype="uint8")
        
        self.skin_mask = cv2.inRange(HSV_image, lower_HSV, upper_HSV)
        self.image_mask = self.skin_mask
        self.skin = cv2.bitwise_and(self.image, self.image, mask=self.image_mask)
        return self.skin

    def __ycbcr_segmentation(self):
        """Phát hiện da sử dụng YCbCr"""
        YCbCr_image = cv2.cvtColor(self.image, cv2.COLOR_BGR2YCR_CB)
        lower_YCbCr = np.array((0, 133, 77), dtype="uint8")
        upper_YCbCr = np.array((255, 173, 127), dtype="uint8")
        
        self.skin_mask = cv2.inRange(YCbCr_image, lower_YCbCr, upper_YCbCr)
        self.image_mask = self.skin_mask
        self.skin = cv2.bitwise_and(self.image, self.image, mask=self.image_mask)
        return self.skin

    def __region_based_segmentation(self):
        """Cải thiện Watershed segmentation"""
        # Giảm iterations từ 3 xuống 2 để giữ chi tiết tốt hơn
        image_foreground = cv2.erode(self.skin_mask, None, iterations=2)

        dilated_binary_image = cv2.dilate(self.skin_mask, None, iterations=2)
        _, image_background = cv2.threshold(dilated_binary_image, 1, 128, cv2.THRESH_BINARY)

        image_marker = cv2.add(image_foreground, image_background)
        image_marker32 = np.int32(image_marker)

        image_marker32 = cv2.watershed(self.image, image_marker32)
        m = cv2.convertScaleAbs(image_marker32)

        _, self.image_mask = cv2.threshold(m, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        
        # Cải thiện blur - sử dụng bilateralBlur để giữ edge tốt hơn
        self.image_mask = cv2.bilateralFilter(self.image_mask, 5, 75, 75)
        
        self.skin = cv2.bitwise_and(self.image, self.image, mask=self.image_mask)
        
        return self.skin

    def __calculate_skin_percentage(self):
        """Tính phần trăm vùng da"""
        if self.image_mask is None:
            self.skin_percentage = 0.0
            return
        
        total_pixels = self.image_mask.size
        skin_pixels = cv2.countNonZero(self.image_mask)
        self.skin_percentage = (skin_pixels / total_pixels) * 100

    def get_results(self):
        """Trả về các ảnh và thông tin xử lý"""
        return {
            'original': self.image,
            'mask': self.image_mask,
            'skin': self.skin,
            'time': self.processing_time,
            'percentage': self.skin_percentage
        }

    def get_skin_percentage(self):
        """Lấy phần trăm da"""
        return self.skin_percentage

    def get_processing_time(self):
        """Lấy thời gian xử lý (ms)"""
        return self.processing_time * 1000