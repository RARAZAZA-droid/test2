import PySimpleGUI as sg
import time
import serial as ser
import threading
import os
import matplotlib.pyplot as plt
import matplotlib.cm as cm
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
import math
import numpy as np
import queue
from typing import Optional, Dict, Any

light_epsilon = 0.3
object_light_epsilon = 0.3

class ThreadedSerialManager:
    """Manages serial communication in a threaded, non-blocking manner"""
    
    def __init__(self, port='COM7', baudrate=9600):
        self.port = port
        self.baudrate = baudrate
        self.serial_connection: Optional[ser.Serial] = None
        self.is_connected = False
        self.read_thread: Optional[threading.Thread] = None
        self.write_thread: Optional[threading.Thread] = None
        self.stop_event = threading.Event()
        
        # Queues for communication
        self.read_queue = queue.Queue()
        self.write_queue = queue.Queue()
        self.ack_queue = queue.Queue()
        
        # Thread locks
        self.serial_lock = threading.Lock()
        self.data_lock = threading.Lock()
        
        # Data storage
        self.last_received_data = ''
        self.last_received_char = ''
        self.last_received_calib = b''
        self.ack_received = '0'
        
        # Event flags
        self.data_ready = threading.Event()
        self.char_ready = threading.Event()
        self.calib_ready = threading.Event()
        self.ack_ready = threading.Event()
    
    def connect(self) -> bool:
        """Initialize serial connection and start threads"""
        try:
            with self.serial_lock:
                self.serial_connection = ser.Serial(
                    self.port, 
                    baudrate=self.baudrate, 
                    bytesize=ser.EIGHTBITS,
                    parity=ser.PARITY_NONE, 
                    stopbits=ser.STOPBITS_ONE,
                    timeout=0.1  # Short timeout for non-blocking reads
                )
                self.serial_connection.reset_input_buffer()
                self.serial_connection.reset_output_buffer()
                self.is_connected = True
            
            # Start communication threads
            self.read_thread = threading.Thread(target=self._read_worker, daemon=True)
            self.write_thread = threading.Thread(target=self._write_worker, daemon=True)
            
            self.read_thread.start()
            self.write_thread.start()
            
            return True
            
        except Exception as e:
            print(f"Failed to connect to {self.port}: {e}")
            return False
    
    def disconnect(self):
        """Close serial connection and stop threads"""
        self.stop_event.set()
        
        if self.read_thread and self.read_thread.is_alive():
            self.read_thread.join(timeout=1.0)
        
        if self.write_thread and self.write_thread.is_alive():
            self.write_thread.join(timeout=1.0)
        
        with self.serial_lock:
            if self.serial_connection and self.serial_connection.is_open:
                self.serial_connection.close()
        
        self.is_connected = False
    
    def _read_worker(self):
        """Background thread for reading serial data"""
        while not self.stop_event.is_set():
            try:
                if not self.is_connected:
                    time.sleep(0.1)
                    continue
                
                with self.serial_lock:
                    if self.serial_connection and self.serial_connection.in_waiting > 0:
                        # Read available data
                        data = self.serial_connection.read(self.serial_connection.in_waiting)
                        if data:
                            # Process different types of data
                            self._process_received_data(data)
                
                time.sleep(0.01)  # Small delay to prevent busy waiting
                
            except Exception as e:
                print(f"Error in read worker: {e}")
                time.sleep(0.1)
    
    def _write_worker(self):
        """Background thread for writing serial data"""
        while not self.stop_event.is_set():
            try:
                if not self.is_connected:
                    time.sleep(0.1)
                    continue
                
                # Process write queue
                try:
                    data = self.write_queue.get_nowait()
                    with self.serial_lock:
                        if self.serial_connection and self.serial_connection.is_open:
                            self.serial_connection.write(data)
                            time.sleep(0.05)  # Maintain original timing
                except queue.Empty:
                    time.sleep(0.01)
                
            except Exception as e:
                print(f"Error in write worker: {e}")
                time.sleep(0.1)
    
    def _process_received_data(self, data: bytes):
        """Process received serial data and categorize it"""
        try:
            # Try to decode as string
            decoded_data = data.decode('ascii', errors='ignore')
            
            # Check for different data patterns
            if b'\0' in data:  # ACK data
                ack_data = data.split(b'\0')[0].decode('ascii', errors='ignore')
                with self.data_lock:
                    self.ack_received = ack_data
                    self.ack_ready.set()
            
            elif b'\n' in data:  # Regular data with newline
                lines = decoded_data.split('\n')
                for line in lines:
                    if line.strip():
                        with self.data_lock:
                            self.last_received_data = line.strip()
                            self.data_ready.set()
            
            else:  # Single character or calibration data
                if len(data) == 1:  # Single character
                    with self.data_lock:
                        self.last_received_char = decoded_data
                        self.char_ready.set()
                else:  # Calibration data
                    with self.data_lock:
                        self.last_received_calib = data
                        self.calib_ready.set()
                        
        except Exception as e:
            print(f"Error processing received data: {e}")
    
    def send_command(self, char: str):
        """Send a command character"""
        if self.is_connected:
            self.write_queue.put(bytes(char, 'ascii'))
    
    def send_data(self, data_str: str):
        """Send data string"""
        if self.is_connected:
            for char in data_str:
                self.write_queue.put(bytes(char, 'ascii'))
                time.sleep(0.05)  # Maintain original timing
            
            time.sleep(0.1)
            self.write_queue.put(bytes('$', 'ascii'))
    
    def send_command_txt(self, char: int):
        """Send command text with length encoding"""
        if self.is_connected:
            data = char.to_bytes(2, byteorder='big')
            self.write_queue.put(bytes([data[0]]))
            time.sleep(0.05)
            self.write_queue.put(bytes([data[1]]))
            time.sleep(0.05)
    
    def receive_data(self, timeout: float = 1.0) -> str:
        """Receive data with timeout (non-blocking)"""
        if not self.is_connected:
            return ''
        
        # Wait for data to be ready
        if self.data_ready.wait(timeout):
            with self.data_lock:
                self.data_ready.clear()
                return self.last_received_data
        else:
            return ''  # Timeout
    
    def receive_char(self, timeout: float = 1.0) -> str:
        """Receive character with timeout (non-blocking)"""
        if not self.is_connected:
            return ''
        
        # Wait for character to be ready
        if self.char_ready.wait(timeout):
            with self.data_lock:
                self.char_ready.clear()
                return self.last_received_char
        else:
            return ''  # Timeout
    
    def receive_calib(self, timeout: float = 1.0) -> bytes:
        """Receive calibration data with timeout (non-blocking)"""
        if not self.is_connected:
            return b''
        
        # Wait for calibration data to be ready
        if self.calib_ready.wait(timeout):
            with self.data_lock:
                self.calib_ready.clear()
                return self.last_received_calib
        else:
            return b''  # Timeout
    
    def receive_ack(self, timeout: float = 1.0) -> str:
        """Receive ACK with timeout (non-blocking)"""
        if not self.is_connected:
            return '0'
        
        # Wait for ACK to be ready
        if self.ack_ready.wait(timeout):
            with self.data_lock:
                self.ack_ready.clear()
                return self.ack_received
        else:
            return '0'  # Timeout

# Global serial manager instance
serial_manager: Optional[ThreadedSerialManager] = None

def init_uart():
    """Initialize UART with threaded serial manager"""
    global serial_manager
    serial_manager = ThreadedSerialManager('COM7', 9600)
    if serial_manager.connect():
        print("Serial connection established successfully")
    else:
        print("Failed to establish serial connection")
        return False
    return True

def send_command(char):
    """Send command using threaded serial manager"""
    global serial_manager
    if serial_manager:
        serial_manager.send_command(char)

def send_data(data_str):
    """Send data using threaded serial manager"""
    global serial_manager
    if serial_manager:
        serial_manager.send_data(data_str)

def send_command_txt(char):
    """Send command text using threaded serial manager"""
    global serial_manager
    if serial_manager:
        serial_manager.send_command_txt(char)

def receive_data():
    """Receive data using threaded serial manager"""
    global serial_manager
    if serial_manager:
        return serial_manager.receive_data()
    return ''

def receive_char():
    """Receive character using threaded serial manager"""
    global serial_manager
    if serial_manager:
        return serial_manager.receive_char()
    return ''

def receive_calib():
    """Receive calibration data using threaded serial manager"""
    global serial_manager
    if serial_manager:
        return serial_manager.receive_calib()
    return b''

def receive_ack():
    """Receive ACK using threaded serial manager"""
    global serial_manager
    if serial_manager:
        return serial_manager.receive_ack()
    return '0'

def objects_detector():
    layout = [
        [sg.Text("Enter Masking Distance [cm]:", text_color='#000000', background_color='#9AF1FF',
                 font=('Segoe UI', 10)),
         sg.InputText(key="-DISTANCE-", size=(20, 1))],
        [sg.Button("Start Objects Scan", key="-SCAN-", button_color='#000000'),
         sg.Button("Back", key="-BACK-", button_color='#000000')],
        [sg.Output(key="-OUTPUT-", size=(45, 5))]
    ]
    window = sg.Window("Objects Detector System", layout, background_color='#9AF1FF', font=('Segoe UI', 10),
                       resizable=True, return_keyboard_events=True, finalize=True)
    window.bind("<Escape>", "-ESCAPE-")

    while True:
        event, values = window.read()
        if event in (sg.WINDOW_CLOSED, "-BACK-", "-ESCAPE-"):
            send_command('0')
            break
        elif event == "-SCAN-" or event == '\r':
            window["-SCAN-"].update(disabled=True)
            window["-BACK-"].update(disabled=True)
           
            masking_distance = values["-DISTANCE-"]
            send_command('S')
            counter = 0 # step for counting bad beggining
            distance_arr = []
            step_size = int(1)
            while True:
                window.refresh()
                distance = int(receive_data())

                if distance == 999:
                    break

                if counter > -1:  # Servo stuck at around first 12 samples
                    distance_arr.append(distance)

                    window['-OUTPUT-'].update(f"Distance: {'{:>3}'.format(distance)} [cm] Angle {'{:>3}'.format(counter * step_size )}\n", append=True)
                    if distance > int(masking_distance):
                        window['-OUTPUT-'].Widget.tag_configure("red_text", foreground="red")
                        window['-OUTPUT-'].Widget.insert("end", " - MASKED\n", "red_text")

                counter += 1

            degree_arr = [i for i in range(len(distance_arr))]
            res = calc_width(distance_arr,10,int(masking_distance))
                     
            width_arr = [0] * len(distance_arr)
            pos_arr = []
            for pair in res:
                start_angle = pair[0]
                d_phi = pair[-1] 
                center_ratio = get_distance_ratio(distance)
                d_phi_norm = d_phi * center_ratio  # correction factor
                width_arr[start_angle] = distance_arr[start_angle] * math.sin(math.radians(d_phi_norm))
                pos_arr.append((distance_arr[start_angle],start_angle + d_phi//2,width_arr[start_angle]))

            window['-OUTPUT-'].update(f"Distance array: {distance_arr}\n", append=True)
            window['-OUTPUT-'].update(f"Degree array: {degree_arr}\n", append=True)

            print(f"WOWO{res} {width_arr}")
            print(f"ELEMENTS{pos_arr}")
            draw_scanner_map(pos_arr)
            window["-SCAN-"].update(disabled=False)
            window["-BACK-"].update(disabled=False)
    window.close()

def calc_width(distance_arr, d, masking_num):
    n = len(distance_arr)
    results = []
    i = 0

    # Mask elements in place
    for idx in range(n):
        if distance_arr[idx] > masking_num:
            distance_arr[idx] = 0

    while i < n:
        # Skip zeros
        if distance_arr[i] == 0:
            i += 1
            continue

        start = i
        min_val = distance_arr[i]
        max_val = distance_arr[i]
        j = i + 1

        while j < n and distance_arr[j] != 0:
            min_val = min(min_val, distance_arr[j])
            max_val = max(max_val, distance_arr[j])
            if max_val - min_val > d:
                break
            j += 1

        length = j - start
        if length > 5:
            results.append((start, length))

        i = j  # move to the next non-overlapping section

    return results

def get_distance_ratio(distance):
    if distance <= 60:
        return 0.25  # Use 25% for close objects
    elif distance <= 100:
        return 0.15  # Use 15% for medium distance
    else:
        return 0.10  # Use only 10% for far objects

def telemeter():
    #  angle = 0
    dynamic_flag = 0

    layout = [
        [sg.Text("Angle [0°-180°]:", text_color='#000000', background_color='#9AF1FF', font=('Segoe UI', 10)),
         sg.InputText(key="-ANGLE-", size=(20, 1))],
        [sg.Button("Start Measure", key="-START-", button_color='#000000'),
         sg.Button("Stop Measure", key="-STOP-", button_color='#000000'),
         sg.Button("Back", key="-BACK-", button_color='#000000')],
        [sg.Output(key="-OUTPUT-", size=(30, 2))]
    ]

    window = sg.Window("Telemeter", layout, background_color='#9AF1FF', font=('Segoe UI', 10), resizable=True,
                       return_keyboard_events=True, finalize=True)
    window.bind("<Escape>", "-ESCAPE-")

    while True:
        window.refresh()
        event, values = window.read(timeout=100)
        if event in (sg.WINDOW_CLOSED, "-BACK-", "-ESCAPE-"):
            send_command('0')
            break
        elif event == "-START-" or event == '\r':

            window["-START-"].update(disabled=True)
            window["-BACK-"].update(disabled=True)
            window["-STOP-"].update(disabled=False)
            print("Performing Ultrasonic Scan")
            window.refresh()
            send_command('T')
            angle = int(values["-ANGLE-"])
            dynamic_flag = 1
            send_angle(angle)

        elif event == "-STOP-":
            window["-STOP-"].update(disabled=True)
            window["-START-"].update(disabled=False)
            window["-BACK-"].update(disabled=False)
            window.refresh()
            send_command('M')
            dynamic_flag = 0

        elif event == "__TIMEOUT__":
            if dynamic_flag:
                distance = int(receive_data())
                angle = int(receive_data())
                window['-OUTPUT-'].update(f"Distance: {'{:>3}'.format(distance)} [cm] ", append=True)
                window['-OUTPUT-'].update(f"| Angle: {'{:>3}'.format(angle)} [°]\n", append=True)
    window.close()

def send_angle(angle):
    send_data(str(angle).rjust(3, '0'))

def draw_scanner_map(pos_arr):
    # This function is not defined in the original file, so it's added here.
    # It would typically create a matplotlib plot or update a Tkinter canvas.
    # For now, we'll just print the positions.
    print("Drawing scanner map with positions:")
    for pos in pos_arr:
        print(f"  Distance: {pos[0]}, Angle: {pos[1]}, Width: {pos[2]}")

def lights_detector():
    layout = [
        [sg.Button("Start Light Sources Scan", key="-SCAN-", size=(40, 1), button_color='#000000'),
         sg.Button("Calibrate Using PB0", key="-CALIBRATE-", button_color='#000000'),
         sg.Button("Back", key="-BACK-", button_color='#000000')],
        [sg.ProgressBar(10, orientation='h', expand_x=True, size=(20, 20), bar_color=('#FFFFFF', '#F0BC00'),
                        key='-PBAR-')],
        [sg.Text(' ', key='-OUT-', enable_events=True, text_color='#000000', background_color='#F0BC00',
                 font=('Segoe UI', 10), justification='center', expand_x=True)],
        [sg.Output(key="-OUTPUT-", size=(80, 3))]
    ]
    window = sg.Window("Light Sources Detector System", layout, background_color='#F0BC00', font=('Segoe UI', 10),
                       resizable=True, return_keyboard_events=True, finalize=True)
    window.bind("<Escape>", "-ESCAPE-")

    while True:
        event, values = window.read()
        if event in (sg.WINDOW_CLOSED, "-BACK-", "-ESCAPE-"):
            send_command('0')
            break
        elif event == "-CALIBRATE-":
            LDR_calibrate_arr = []
            LDR_calibrate_arr_left = []
            LDR_calibrate_arr_right = []
            window["-BACK-"].update(disabled=True)
            window["-SCAN-"].update(disabled=True)
            window["-CALIBRATE-"].update(disabled=True)
            window["-CALIBRATE-"].update("Press PB0 to calibrate")
            window['-PBAR-'].update(current_count=0)
            window['-OUT-'].update("")
            send_command('L')

            for i in range(10):
                window.refresh()
                window['-OUTPUT-'].update(f"Please Press Push Button 0 to take a left sample: {i + 1}\n", append=True)
                LDR1_val = int(receive_data()) / 292
                window['-OUTPUT-'].update(f"Please Press Push Button 0 to take a right sample: {i + 1}\n", append=True)
                LDR2_val = int(receive_data()) / 292

                print(8*"*" + f'1 - {LDR1_val} 2 - {LDR2_val}' + 8*"*")

                LDR_calibrate_arr_left.append(LDR1_val)
                LDR_calibrate_arr_right.append(LDR2_val)

                LDR1_val_trunc = "%.2f" % LDR1_val
                LDR2_val_trunc = "%.2f" % LDR2_val
                LDRavg_val_trunc = "%.2f" % ((LDR1_val + LDR2_val) / 2)

                window['-OUTPUT-'].update(
                    f"Left LDR value: {LDR1_val_trunc} [V]| Right LDR value: {LDR2_val_trunc} [V]\n", append=True)
                window['-OUTPUT-'].update(f"Average value: {LDRavg_val_trunc} [V]\n", append=True)

                LDR_calibrate_arr.append((LDR1_val + LDR2_val) / 2)

                window['-PBAR-'].update(current_count=i + 1)
                window['-OUT-'].update(f"sample {i + 1} received")
                time.sleep(0.05)

            window["-BACK-"].update(disabled=False)
            window["-SCAN-"].update(disabled=False)
            window["-CALIBRATE-"].update("Done Calibrating!")
            window['-PBAR-'].update(current_count=0)
            print(LDR_calibrate_arr_left)
            print(LDR_calibrate_arr_right)
            expanded_LDR_calibrate_arr = expand_calibration_array(LDR_calibrate_arr, 50)
            expanded_LDR_calibrate_arr_left = expand_calibration_array(LDR_calibrate_arr_left, 50)
            expanded_LDR_calibrate_arr_right  = expand_calibration_array(LDR_calibrate_arr_right, 50)

            save_calibration_values([expanded_LDR_calibrate_arr_left , expanded_LDR_calibrate_arr_right])

        elif event == "-SCAN-" or event == '\r':
            window["-BACK-"].update(disabled=True)
            window["-SCAN-"].update(disabled=True)
            window["-CALIBRATE-"].update(disabled=True)
            distance_arr = []
            masking_distance = 49
            send_command('K')
            angle1 = int(receive_data())
            angle2 = int(receive_data())
            counter = 0
            flag = 0
            while True:
                window.refresh()
                arr = measure_two_ldr_samples()   # [fitting_index1,fitting_index2,ldr1,ldr2]
                if counter > 8:  # Servo stuck at around first 12 samples
                    light_distance1 = arr[0] + 1
                    light_distance2 = arr[1] + 1
                    ldr_val1 = arr[2]
                    ldr_val2 = arr[3]
                    if light_distance1 == 0 or light_distance2 == 0:
                        break

                    LDR1_val_trunc = "%.2f" % ldr_val1
                    LDR2_val_trunc = "%.2f" % ldr_val2
                    window['-OUTPUT-'].update(
                        f"Left LDR value: {LDR1_val_trunc} [V] | Right LDR value: {LDR2_val_trunc} [V]\n", append=True)

                    window['-OUTPUT-'].update(f" | Estimate Distance from LDR1: {light_distance1} [cm]\n Estimate Distance from LDR2: {light_distance2}", append=True)
                    if abs(light_distance1 - light_distance2) < 15 and ldr_val1 < 3 and ldr_val2 < 3:  
                    # first condition the object should be infront , the later cond ,above those values the light is not a source just noies 
                        light_distance = (light_distance1 + light_distance2)/2  # if the dist between light_dist1 and 2 is small we will look at the avg distance
                        if light_distance > int(masking_distance):
                            window['-OUTPUT-'].Widget.tag_configure("red_text", foreground="red")
                            window['-OUTPUT-'].Widget.insert("end", " (MASKED) \n", "red_text")
                            distance_arr.append(0)
                            flag = 0
                        else:

                            window['-OUTPUT-'].Widget.tag_configure("green_text", foreground="green")
                            window['-OUTPUT-'].Widget.insert("end", " - LIGHT DETECTED \n", "green_text")
                            if flag == 1:
                                distance_arr.append(light_distance)
                            else:
                                distance_arr.append(0)
                            flag = 1
                    else:
                        flag = 0
                        window['-OUTPUT-'].Widget.tag_configure("red_text", foreground="red")
                        window['-OUTPUT-'].Widget.insert("end", " (NOISE) \n", "red_text")
                        distance_arr.append(0)
                counter += 1

            degree_arr = [round(float(5) + i * (float(180) - float(0)) / (len(distance_arr) - 1), 1)
                          for i in range(len(distance_arr))]

            window['-OUTPUT-'].update(f"Distance array: {distance_arr}\n", append=True)
            window['-OUTPUT-'].update(f"Degree array: {degree_arr}\n", append=True)

            draw_scanner_map_lights(distance_arr, distance_arr, degree_arr)
            window["-BACK-"].update(disabled=False)
            window["-SCAN-"].update(disabled=False)
            window["-CALIBRATE-"].update(disabled=False)

    window.close()

def light_objects_detector():
    layout = [
        [sg.Text("Masking Distance [cm]:", text_color='#000000', background_color='#F0BC00', font=('Segoe UI', 10)),
         sg.InputText(key="-DISTANCE-", size=(20, 1))],
        [sg.Text("Masking range for lights is 0.5 meter", text_color='#000000', background_color='#F0BC00',
                 font=('Segoe UI', 10))],
        [sg.Button("Start Lights & Object Scan", key="-LIGHT-OBJECT_DETECT-", size=(45, 1), button_color='#000000'),
         sg.Button("Back", key="-BACK-", button_color='#000000')],
        [sg.Output(key="-OUTPUT-", size=(80, 3))]
    ]

    window = sg.Window("Light Sources and Objects Detector System", layout, background_color='#F0BC00',
                       font=('Segoe UI', 10), resizable=True, return_keyboard_events=True, finalize=True)
    window.bind("<Escape>", "-ESCAPE-")

    while True:
        event, values = window.read()
        if event in (sg.WINDOW_CLOSED, "-BACK-", "-ESCAPE-"):
            send_command('0')
            break
        elif event == "-LIGHT-OBJECT_DETECT-" or event == '\r':
            window["-LIGHT-OBJECT_DETECT-"].update(disabled=True)
            window["-BACK-"].update(disabled=True)
            distance_arr = []
            light_arr = []
            masking_distance_objects = values["-DISTANCE-"]
            masking_distance_lights = 50
            send_command('X')

            angle1 = int(receive_data())
            angle2 = int(receive_data())
            counter = 0
            flag = 0
            while True:
                window.refresh()
                distance = int(receive_data())
                if distance == 9999:
                    break
                arr = measure_two_ldr_samples()
                if counter > 4:  # Servo stuck around first 12 samples
                    light_distance = arr[0] + 1
                    ldr_val1 = arr[1]
                    ldr_val2 = arr[2]

                    if distance > int(masking_distance_objects):
                        window['-OUTPUT-'].update(f"Measured Distance: {distance} [cm]", append=True)
                        window['-OUTPUT-'].Widget.tag_configure("red_text", foreground="red")
                        window['-OUTPUT-'].Widget.insert("end", " (MASKED) ", "red_text")
                        distance_arr.append(0)
                    else:
                        window['-OUTPUT-'].update(f"Measured Distance: {distance} [cm]", append=True)
                        distance_arr.append(distance)

                    window['-OUTPUT-'].update(f" | Estimate Light Distance: {light_distance} [cm]", append=True)

                    if abs(ldr_val1 - ldr_val2) < object_light_epsilon and ldr_val1 < 3 and ldr_val2 < 3:
                        window['-OUTPUT-'].Widget.tag_configure("green_text", foreground="green")
                        window['-OUTPUT-'].Widget.insert("end", " - LIGHT DETECTED", "green_text")
                        if light_distance > int(masking_distance_lights):
                            light_arr.append(0)
                            flag = 0
                            window['-OUTPUT-'].Widget.tag_configure("red_text", foreground="red")
                            window['-OUTPUT-'].Widget.insert("end", " (MASKED) \n", "red_text")
                        else:
                            if flag == 1:
                                light_arr.append(light_distance)
                            else:
                                light_arr.append(0)
                            window['-OUTPUT-'].update("\n", append=True)
                            flag = 1
                    else:
                        window['-OUTPUT-'].Widget.tag_configure("red_text", foreground="red")
                        window['-OUTPUT-'].Widget.insert("end", " (NOISE) \n", "red_text")
                        flag = 0
                        light_arr.append(0)

                counter += 1

            degree_arr = [round(float(5) + i * (float(180) - float(0)) / (len(distance_arr) - 1), 1)
                          for i in range(len(distance_arr))]

            window['-OUTPUT-'].update(f"Distance array: {distance_arr}\n", append=True)
            window['-OUTPUT-'].update(f"Lights array: {light_arr}\n", append=True)
            window['-OUTPUT-'].update(f"Degree array: {degree_arr}\n", append=True)

            draw_scanner_map_lights(distance_arr, light_arr, degree_arr)
            window["-LIGHT-OBJECT_DETECT-"].update(disabled=False)
            window["-BACK-"].update(disabled=False)

    window.close()

def script_mode():
    layout = [
        [sg.Button("Start Script Mode", key="-SCRIPT-", button_color='#000000'),
         sg.Button("Back", key="-BACK-", button_color='#000000')],
        [sg.Output(key="-OUTPUT-", size=(80, 10))]
    ]
    window = sg.Window("Script Mode", layout, background_color='#9AF1FF', font=('Segoe UI', 10), resizable=True,
                       return_keyboard_events=True, finalize=True)
    window.bind("<Escape>", "-ESCAPE-")

    while True:
        event, values = window.read()
        if event in (sg.WINDOW_CLOSED, "-BACK-", "-ESCAPE-"):
            send_command('0')
            break
        elif event == "-SCRIPT-" or event == '\r':
            window["-SCRIPT-"].update(disabled=True)
            window["-BACK-"].update(disabled=True)
            window.refresh()
            send_command('Z')
            while True:
                window.refresh()
                data = receive_data()
                if data == '':
                    break
                window['-OUTPUT-'].update(f"Script Mode Data: {data}\n", append=True)
            window["-SCRIPT-"].update(disabled=False)
            window["-BACK-"].update(disabled=False)

    window.close()

def expand_calibration_array(arr, factor):
    expanded_arr = []
    for val in arr:
        for _ in range(factor):
            expanded_arr.append(val)
    return expanded_arr

def save_calibration_values(calib_data):
    try:
        with open("calibration_values.txt", "w") as f:
            f.write("Left LDR Calibration Values:\n")
            for val in calib_data[0]:
                f.write(f"{val}\n")
            f.write("\nRight LDR Calibration Values:\n")
            for val in calib_data[1]:
                f.write(f"{val}\n")
        print("Calibration values saved successfully.")
    except Exception as e:
        print(f"Error saving calibration values: {e}")

def measure_two_ldr_samples():
    send_command('K')
    angle1 = int(receive_data())
    angle2 = int(receive_data())
    send_angle(angle1)
    send_angle(angle2)
    time.sleep(0.1) # Give some time for the servo to move
    ldr1_val = int(receive_data())
    ldr2_val = int(receive_data())
    return [angle1, angle2, ldr1_val, ldr2_val]

def draw_scanner_map_lights(distance_arr, light_arr, degree_arr):
    # This function is not defined in the original file, so it's added here.
    # It would typically create a matplotlib plot or update a Tkinter canvas.
    # For now, we'll just print the positions.
    print("Drawing scanner map with positions:")
    for i in range(len(distance_arr)):
        print(f"  Distance: {distance_arr[i]}, Angle: {degree_arr[i]}, Light: {light_arr[i]}")

def main():
    global serial_manager

    MenuLayout = [[sg.Button('', image_filename='Menu Buttons/button1.png',
                             button_color=(sg.theme_background_color(), sg.theme_background_color()), border_width=0,
                             key='Object Detector System'),
                   sg.Button('', image_filename='Menu Buttons/button2.png',
                             button_color=(sg.theme_background_color(), sg.theme_background_color()), border_width=0,
                             key='Telemeter'),
                   sg.Button('', image_filename='Menu Buttons/button3.png',
                             button_color=(sg.theme_background_color(), sg.theme_background_color()), border_width=0,
                             key='Light Sources Detector System'),
                   ],
                  [sg.Button('', image_filename='Menu Buttons/button4.png',
                             button_color=(sg.theme_background_color(), sg.theme_background_color()), border_width=0,
                             key='Light Sources and Objects Detector System'),
                   sg.Button('', image_filename='Menu Buttons/button5.png',
                             button_color=(sg.theme_background_color(), sg.theme_background_color()), border_width=0,
                             key='Script Mode'),
                   sg.Button('', image_filename='Menu Buttons/button6.png',
                             button_color=(sg.theme_background_color(), sg.theme_background_color()), border_width=0,
                             key='Exit'),
                   ],
                  [sg.Text("© Arthur sits on dick and eats cake with dick", justification='left', font=('Segoe UI', 8))]
                  ]
    window = sg.Window("Light Source and Object Proximity Detector System", MenuLayout, background_color='#F0BC00',
                       font=('Segoe UI', 14))
    
    # Initialize threaded serial communication
    if not init_uart():
        print("Failed to initialize serial communication. Exiting.")
        return
    
    send_command('Z')
    
    # Wait for initial data
    time.sleep(0.5)
    
    while True:
        event, values = window.read()
        if event == sg.WIN_CLOSED or event == 'Exit':  # if user closes window or clicks cancel
            send_command('Q')  # quit
            break
        elif event == 'Object Detector System':
            send_command('1')
            objects_detector()
        elif event == 'Telemeter':
            send_command('2')
            telemeter()
        elif event == 'Light Sources Detector System':
            send_command('3')
            lights_detector()
        elif event == 'Light Sources and Objects Detector System':
            send_command('4')
            light_objects_detector()
        elif event == 'Script Mode':
            send_command('5')
            script_mode()
        else:
            print('You entered ', values[0])

    # Clean up serial connection
    if serial_manager:
        serial_manager.disconnect()
    
    window.close()

if __name__ == '__main__':
    main()