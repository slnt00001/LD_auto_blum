import os
import time
import random
import math
import cv2
import keyboard
import mss
import numpy as np
import pygetwindow as gw
import win32api
import win32con
import warnings
from pywinauto import Application
import subprocess
import requests
from selenium import webdriver
from selenium.webdriver.common.by import By
from bs4 import BeautifulSoup



url = "https://whoer.net/ru"

target_percentage = 0.08
collect_freeze = 1
choice = 0
CHECK_INTERVAL = 5
count_blum_attempts = 0
num_ld = 0

warnings.filterwarnings("ignore", category=UserWarning, module='pywinauto')

# Функція для управління мобільними даними на модемі
def toggle_mobile_data():
    # Ініціалізація браузера
    driver = webdriver.Chrome()

    # Відкриваємо сторінку модема
    driver.get("http://192.168.8.1/html/home.html")
    time.sleep(2)

    # Натискання кнопки мобільної передачі даних
    try:
        mobile_data_button = driver.find_element(By.ID, "mobile_connect_btn")
        mobile_data_button.click()
        print("Кнопку 'Мобильная передача данных' натиснуто для вимкнення.")
        time.sleep(2)  # Затримка перед повторним натисканням
        mobile_data_button.click()
        time.sleep(7)
        print("Кнопку 'Мобильная передача данных' натиснуто для ввімкнення.")

        response = requests.get(url)

        if response.status_code == 200:
            # Парсинг HTML контенту
            soup = BeautifulSoup(response.text, "html.parser")
    
            # Знаходження елементу з IP-адресою
            ip_element = soup.find('strong', {'class': 'your-ip'})
    
            if ip_element:
                # Виведення IP
                ip = ip_element.get_text(strip=True)
                print(f"Ваш IP: {ip}")

    except Exception as e:
        print(f"Помилка при перемиканні мобільних даних: {e}")
    finally:
        driver.quit()
        print("Браузер закрито.")

# Функція для запуску емулятора
def start_emulator(instance_number):
    emulator_path = "E:\LDPlayer\LDPlayer9\dnplayer.exe"  # Шлях до dnplayer.exe
    subprocess.Popen([emulator_path, f"index={instance_number}"])
    print(f"Емулятор {instance_number} запущено.")

# Функція для закриття емулятора
def close_emulator():
    subprocess.call("taskkill /f /im dnplayer.exe", shell=True)
    print("Емулятор закрито.")

def list_windows_by_title(title_keywords):
    windows = gw.getAllWindows()
    filtered_windows = []
    for window in windows:
        for keyword in title_keywords:
            if keyword.lower() in window.title.lower():
                filtered_windows.append((window.title, window._hWnd))
                break
    return filtered_windows


class Logger:
    def __init__(self, prefix=None):
        self.prefix = prefix

    def log(self, data: str):
        if self.prefix:
            print(f"{self.prefix} {data}")
        else:
            print(data)


class AutoClicker:
    def __init__(self, hwnd, target_colors_hex, nearby_colors_hex, threshold, logger, target_percentage, collect_freeze):
        self.hwnd = hwnd
        self.target_colors_hex = target_colors_hex
        self.nearby_colors_hex = nearby_colors_hex
        self.threshold = threshold
        self.logger = logger
        self.target_percentage = target_percentage
        self.collect_freeze = collect_freeze
        self.clicked_points = []
        self.iteration_count = 0
        self.last_check_time = time.time()
        self.last_freeze_check_time = time.time()
        self.freeze_cooldown_time = 0
        self.count_blum_attempts = 0

    @staticmethod
    def hex_to_hsv(hex_color):
        hex_color = hex_color.lstrip('#')
        h_len = len(hex_color)
        rgb = tuple(int(hex_color[i:i + h_len // 3], 16) for i in range(0, h_len, h_len // 3))
        rgb_normalized = np.array([[rgb]], dtype=np.uint8)
        hsv = cv2.cvtColor(rgb_normalized, cv2.COLOR_RGB2HSV)
        return hsv[0][0]

    @staticmethod
    def click_at(x, y):
        try:
            if not (0 <= x < win32api.GetSystemMetrics(0) and 0 <= y < win32api.GetSystemMetrics(1)):
                raise ValueError(f"Off-screen coordinates: ({x}, {y})")
            win32api.SetCursorPos((x, y))
            win32api.mouse_event(win32con.MOUSEEVENTF_LEFTDOWN, x, y, 0, 0)
            win32api.mouse_event(win32con.MOUSEEVENTF_LEFTUP, x, y, 0, 0)
        except Exception as e:
            print(f"Error setting cursor position: {e}")

    def is_near_color(self, hsv_img, center, target_hsvs, radius=8):
        x, y = center
        height, width = hsv_img.shape[:2]
        for i in range(max(0, x - radius), min(width, x + radius + 1)):
            for j in range(max(0, y - radius), min(height, y + radius + 1)):
                distance = math.sqrt((x - i) ** 2 + (y - j) ** 2)
                if distance <= radius:
                    pixel_hsv = hsv_img[j, i]
                    for target_hsv in target_hsvs:
                        if np.allclose(pixel_hsv, target_hsv, atol=[1, 50, 50]):
                            return True
        return False

    def check_and_click_play_button(self, sct, monitor):
        current_time = time.time()
        if current_time - self.last_check_time >= CHECK_INTERVAL:
            self.last_check_time = current_time
            templates = [
                cv2.imread(os.path.join("template_png", "template_play_button.png"), cv2.IMREAD_GRAYSCALE),
                cv2.imread(os.path.join("template_png", "beta.png"), cv2.IMREAD_GRAYSCALE),
                cv2.imread(os.path.join("template_png", "close_button.png"), cv2.IMREAD_GRAYSCALE),
                cv2.imread(os.path.join("template_png", "captcha.png"), cv2.IMREAD_GRAYSCALE)
            ]

            for template in templates:
                if template is None:
                    self.logger.log("Unable to load template file.")
                    continue

                template_height, template_width = template.shape

                img = np.array(sct.grab(monitor))
                img_gray = cv2.cvtColor(img, cv2.COLOR_BGRA2GRAY)

                res = cv2.matchTemplate(img_gray, template, cv2.TM_CCOEFF_NORMED)
                loc = np.where(res >= self.threshold)

                matched_points = list(zip(*loc[::-1]))

                if matched_points:
                    pt_x, pt_y = matched_points[0]
                    cX = pt_x + template_width // 2 + monitor["left"]
                    cY = pt_y + template_height // 2 + monitor["top"]

                    self.click_at(cX, cY)
                    self.logger.log(f'Button pressed: {cX} {cY}')
                    self.clicked_points.append((cX, cY))

                    if template is templates[1]:
                        self.count_blum_attempts += 1
                        self.logger.log(f"Натискання на play_button1, кількість натискань: {self.count_blum_attempts}")
                    break 

    def click_color_areas(self):
        app = Application().connect(handle=self.hwnd)
        window = app.window(handle=self.hwnd)
        window.set_focus()

        target_hsvs = [self.hex_to_hsv(color) for color in self.target_colors_hex]
        nearby_hsvs = [self.hex_to_hsv(color) for color in self.nearby_colors_hex]

        with mss.mss() as sct:
            while True:
                rect = window.rectangle()
                monitor = {
                        "top": rect.top,
                        "left": rect.left,
                        "width": rect.width(),
                        "height": rect.height()
                }
                img = np.array(sct.grab(monitor))
                img_bgr = cv2.cvtColor(img, cv2.COLOR_BGRA2BGR)
                hsv = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2HSV)

                for target_hsv in target_hsvs:
                    lower_bound = np.array([max(0, target_hsv[0] - 1), 30, 30])
                    upper_bound = np.array([min(179, target_hsv[0] + 1), 255, 255])
                    mask = cv2.inRange(hsv, lower_bound, upper_bound)
                    contours, _ = cv2.findContours(mask, cv2.RETR_TREE, cv2.CHAIN_APPROX_SIMPLE)

                    num_contours = len(contours)
                    num_to_click = int(num_contours * self.target_percentage)
                    contours_to_click = random.sample(contours, num_to_click)

                    for contour in reversed(contours_to_click):
                        if cv2.contourArea(contour) < 6:
                            continue

                        M = cv2.moments(contour)
                        if M["m00"] == 0:
                            continue
                        cX = int(M["m10"] / M["m00"]) + monitor["left"]
                        cY = int(M["m01"] / M["m00"]) + monitor["top"]

                        if not self.is_near_color(hsv, (cX - monitor["left"], cY - monitor["top"]), nearby_hsvs):
                            continue

                        if any(math.sqrt((cX - px) ** 2 + (cY - py) ** 2) < 35 for px, py in self.clicked_points):
                            continue
                        cY += 5
                        self.click_at(cX, cY)
                        self.logger.log(f'Clicked: {cX} {cY}')
                        self.clicked_points.append((cX, cY))

                if self.collect_freeze:
                    self.check_and_click_freeze_button(sct, monitor)
                self.check_and_click_play_button(sct, monitor)
                time.sleep(0.1)
                self.iteration_count += 1
                if self.iteration_count >= 5:
                    self.clicked_points.clear()
                    self.iteration_count = 0

    def check_and_click_freeze_button(self, sct, monitor):
        freeze_colors_hex = ["#82dce9", "#55ccdc"] 
        freeze_hsvs = [self.hex_to_hsv(color) for color in freeze_colors_hex]
        current_time = time.time()
        if current_time - self.last_freeze_check_time >= 1 and current_time >= self.freeze_cooldown_time:
            self.last_freeze_check_time = current_time
            img = np.array(sct.grab(monitor))
            img_bgr = cv2.cvtColor(img, cv2.COLOR_BGRA2BGR)
            hsv = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2HSV)
            for freeze_hsv in freeze_hsvs:
                lower_bound = np.array([max(0, freeze_hsv[0] - 1), 30, 30])
                upper_bound = np.array([min(179, freeze_hsv[0] + 1), 255, 255])
                mask = cv2.inRange(hsv, lower_bound, upper_bound)
                contours, _ = cv2.findContours(mask, cv2.RETR_TREE, cv2.CHAIN_APPROX_SIMPLE)

                for contour in contours:
                    if cv2.contourArea(contour) < 3:
                        continue

                    M = cv2.moments(contour)
                    if M["m00"] == 0:
                        continue
                    cX = int(M["m10"] / M["m00"]) + monitor["left"]
                    cY = int(M["m01"] / M["m00"]) + monitor["top"]

                    self.click_at(cX, cY)
                    self.logger.log(f'Clicking on the freezer: {cX} {cY}')
                    self.freeze_cooldown_time = time.time() + 4  
                    return 

def get_hwnd():
    windows = list_windows_by_title(keywords)
    if windows:
        if 0 <= choice < len(windows):
            return windows[choice][1]
    return None










if __name__ == "__main__":
    
    if count_blum_attempts == 0:
        print(f"\n--- Запуск циклу {num_ld + 1} ---")
        start_emulator(num_ld)
    elif count_blum_attempts >= 1:
        time.sleep(2)
        close_emulator()
        time.sleep(2)
        toggle_mobile_data()
        count_blum_attempts = 0
        num_ld += 1
    

    current_dir = os.path.dirname(os.path.abspath(__file__))
    os.chdir(current_dir)

    keywords = ["sheep", "sheep1"]
    while True:
        hwnd = get_hwnd()
        if hwnd is not None:
            print("Вікно знайдено")
            break
        else:
            time.sleep(3)
            print("Вікно не знайдено, чекаю...")

   
    logger = Logger("[BlumAutoClicker]")

    target_colors_hex = ["#c9e100", "#bae70e"]
    nearby_colors_hex = ["#abff61", "#87ff27"]
    threshold = 0.8  

    auto_clicker = AutoClicker(hwnd, target_colors_hex, nearby_colors_hex, threshold, logger, target_percentage, collect_freeze)

    try:
        auto_clicker.click_color_areas()
    except Exception as e:
        logger.log(f"There is something wrong:{e}")
    for i in reversed(range(5)):
        print(f"The script will exit when:{i}")
        time.sleep(1)
