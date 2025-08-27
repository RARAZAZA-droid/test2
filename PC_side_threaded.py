import PySimpleGUI as sg
import time
import threading
import os
import matplotlib.pyplot as plt
import matplotlib.cm as cm
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
import math
import numpy as np
from threaded_serial import ThreadedSerial

light_epsilon = 0.3
object_light_epsilon = 0.3

# Global variables for threaded serial communication
threaded_serial = None
ACK = '0'
inChar = '0'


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

        # Find the start of a contiguous sequence
        start = i
        sum_d = 0
        count = 0

        # Accumulate the sum and count for the contiguous sequence
        while i < n and distance_arr[i] != 0:
            sum_d += distance_arr[i]
            count += 1
            i += 1

        # Check if the sequence is long enough
        if count >= d:
            average_d = sum_d / count
            results.append((start, average_d, count))

    return results


def telemeter():
    layout = [
        [sg.Text("To stop the telemeter please press Escape or click Back", text_color='#000000',
                 background_color='#9AF1FF',
                 font=('Segoe UI', 10))],
        [sg.Button("Back", key="-BACK-", button_color='#000000')],
        [sg.Output(key="-OUTPUT-", size=(50, 25))]
    ]
    window = sg.Window("Telemeter", layout, background_color='#9AF1FF', font=('Segoe UI', 10),
                       resizable=True, return_keyboard_events=True, finalize=True)
    window.bind("<Escape>", "-ESCAPE-")

    while True:
        event, values = window.read(timeout=1)
        if event in (sg.WINDOW_CLOSED, "-BACK-", "-ESCAPE-"):
            send_command('0')
            break
        elif event == "__TIMEOUT__":
            window["-BACK-"].update(disabled=True)
            distance = receive_data()
            if distance == "999":
                break
            window['-OUTPUT-'].update(f"Distance: {distance} [cm]\n", append=True)
            window["-BACK-"].update(disabled=False)
    window.close()


def lights_detector():
    layout = [
        [sg.Text("To stop the lights detector please press Escape or click Back", text_color='#000000',
                 background_color='#9AF1FF',
                 font=('Segoe UI', 10))],
        [sg.Button("Back", key="-BACK-", button_color='#000000')],
        [sg.Output(key="-OUTPUT-", size=(50, 25))]
    ]
    window = sg.Window("Lights Detector", layout, background_color='#9AF1FF', font=('Segoe UI', 10),
                       resizable=True, return_keyboard_events=True, finalize=True)
    window.bind("<Escape>", "-ESCAPE-")

    while True:
        event, values = window.read(timeout=1)
        if event in (sg.WINDOW_CLOSED, "-BACK-", "-ESCAPE-"):
            send_command('0')
            break
        elif event == "__TIMEOUT__":
            window["-BACK-"].update(disabled=True)

            light_data = receive_data()
            
            # Split the received data
            data_parts = light_data.split(',')
            if len(data_parts) >= 3:
                distance = data_parts[0]
                angle = data_parts[1]
                light_val = data_parts[2]
                if distance == "999":
                    break
                distance_f = float(distance)
                angle_f = float(angle)
                light_val_f = float(light_val)
                
                norm_light = map_ldr_val_to_light_range(light_val_f)
                
                window['-OUTPUT-'].update(
                    f"Distance: {distance} [cm] Angle: {angle} [°] LDR Value: {light_val} Norm Light: {norm_light:.2f}\n",
                    append=True)
                
                # Determine if it's a light source based on normalized light value
                if norm_light > light_epsilon:
                    window['-OUTPUT-'].Widget.tag_configure("yellow_text", foreground="orange")
                    window['-OUTPUT-'].Widget.insert("end", " - LIGHT SOURCE\n", "yellow_text")
                    
            window["-BACK-"].update(disabled=False)
    window.close()


def light_objects_detector():
    layout = [
        [sg.Text("Enter Masking Distance [cm]:", text_color='#000000', background_color='#9AF1FF',
                 font=('Segoe UI', 10)),
         sg.InputText(key="-DISTANCE-", size=(20, 1))],
        [sg.Button("Start Light and Objects Scan", key="-SCAN-", button_color='#000000'),
         sg.Button("Back", key="-BACK-", button_color='#000000')],
        [sg.Output(key="-OUTPUT-", size=(45, 25))]
    ]
    window = sg.Window("Light Sources and Objects Detector System", layout, background_color='#9AF1FF', font=('Segoe UI', 10),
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
            send_command('L')  # Send L command for light and object detection
            counter = 0
            distance_arr = []
            light_arr = []
            angle_arr = []
            
            while True:
                window.refresh()
                received_data = receive_data()
                
                # Parse the received data (distance,angle,light)
                data_parts = received_data.split(',')
                
                if len(data_parts) >= 3:
                    distance = int(data_parts[0])
                    angle = int(data_parts[1])
                    light_val = float(data_parts[2])
                    
                    if distance == 999:
                        break
                    
                    if counter > -1:  # Servo stuck at around first 12 samples
                        distance_arr.append(distance)
                        light_arr.append(light_val)
                        angle_arr.append(angle)
                        
                        norm_light = map_ldr_val_to_light_range(light_val)
                        
                        window['-OUTPUT-'].update(
                            f"Distance: {'{:>3}'.format(distance)} [cm] Angle {'{:>3}'.format(angle)} [°] Light: {norm_light:.2f}\n", 
                            append=True)
                        
                        # Check for masking
                        if distance > int(masking_distance):
                            window['-OUTPUT-'].Widget.tag_configure("red_text", foreground="red")
                            window['-OUTPUT-'].Widget.insert("end", " - MASKED", "red_text")
                            
                        # Check for light source
                        if norm_light > object_light_epsilon and distance < int(masking_distance):
                            window['-OUTPUT-'].Widget.tag_configure("yellow_text", foreground="orange")
                            window['-OUTPUT-'].Widget.insert("end", " - LIGHT SOURCE", "yellow_text")
                            
                        window['-OUTPUT-'].Widget.insert("end", "\n")
                
                counter += 1
            
            # Process results and create visualization
            processed_distances = []
            processed_lights = []
            processed_angles = []
            
            for i, (dist, light, angle) in enumerate(zip(distance_arr, light_arr, angle_arr)):
                norm_light = map_ldr_val_to_light_range(light)
                processed_distances.append(dist)
                processed_lights.append(norm_light)
                processed_angles.append(angle)
            
            draw_scanner_map_lights(processed_distances, processed_lights, processed_angles)
            window["-SCAN-"].update(disabled=False)
            window["-BACK-"].update(disabled=False)
    window.close()


def send_file_with_flag(command_char, file_path, is_text_file):
    global ACK
    global window
    send_command(command_char)
    with open(file_path, 'r') as file:
        file_contents = file.read()
    
    if is_text_file:  # text file
        for char in file_contents:
            send_command_txt(ord(char))
        send_command_txt(0)
        window['Script Transferred'].update('Text File Transferred')
    else:  # script file
        command_string = command_encoder(file_contents)
        lines = command_string.split('\n')
        
        for line in lines:
            line = line.strip()  # Remove leading/trailing whitespace
            if line:  # Check if the line is not empty
                hex_value = int(line, 16)  # Convert hexadecimal string to integer
                send_command_txt(hex_value)
        send_command_txt(0)  # End of file marker
        window['Script Transferred'].update('Script File Transferred')


def script_mode():
    global ACK
    global window
    working_directory = "C:\\Users\\97254\\Desktop\\code\\python_vs\\Scripts"

    layout = [
        [sg.Radio("Script File", "RADIO1", key="-SCRIPT-", default=True, text_color='#000000', background_color="#F0BC00"),
         sg.Radio("Text File", "RADIO1", key="-TEXT-", text_color='#000000', background_color="#F0BC00")],
        [sg.Text("Choose a TXT file to upload:", text_color='#000000', background_color="#F0BC00",
                 font=('Segoe UI', 10))],
        [sg.InputText(key="-FILE_PATH-", size=(70, 1)),
         sg.FileBrowse(initial_folder=working_directory, file_types=[("text Files", "*.txt")], button_color='#000000')],
        [sg.Button("Upload Script1", key="-UPLOAD1-", button_color='#000000'),
         sg.Button("Play Script1", key="-PLAY1-", button_color='#000000')],
        [sg.Button("Upload Script2", key="-UPLOAD2-", button_color='#000000'),
         sg.Button("Play Script2", key="-PLAY2-", button_color='#000000')],
        [sg.Button("Upload Script3", key="-UPLOAD3-", button_color='#000000'),
         sg.Button("Play Script3", key="-PLAY3-", button_color='#000000')],
        [sg.Button("Upload Script4", key="-UPLOAD4-", button_color='#000000'),
         sg.Button("Play Script4", key="-PLAY4-", button_color='#000000')],
        [sg.Button("Upload Script5", key="-UPLOAD5-", button_color='#000000'),
         sg.Button("Play Script5", key="-PLAY5-", button_color='#000000')],
        [sg.Button("Upload Script6", key="-UPLOAD6-", button_color='#000000'),
         sg.Button("Play Script6", key="-PLAY6-", button_color='#000000')],
        [sg.Button("Upload Script7", key="-UPLOAD7-", button_color='#000000'),
         sg.Button("Play Script7", key="-PLAY7-", button_color='#000000')],
        [sg.Button("Upload Script8", key="-UPLOAD8-", button_color='#000000'),
         sg.Button("Play Script8", key="-PLAY8-", button_color='#000000')],
        [sg.Button("Upload Script9", key="-UPLOAD9-", button_color='#000000'),
         sg.Button("Play Script9", key="-PLAY9-", button_color='#000000')],
        [sg.Button("Upload Script10", key="-UPLOAD10-", button_color='#000000'),
         sg.Button("Play Script10", key="-PLAY10-", button_color='#000000')],
        [sg.Exit(button_color='#000000', key="-BACK-")],
        [sg.Text(key='Script Transferred', text_color='#000000', background_color='#F0BC00', font=('Segoe UI', 10))],
        [sg.Output(key="-OUTPUT-", size=(75, 5))]

    ]

    window = sg.Window("Upload File", layout, background_color='#F0BC00', font=('Segoe UI', 10), resizable=True,
                       return_keyboard_events=True, finalize=True)
    window.bind("<Escape>", "-ESCAPE-")

    while True:
        window.refresh()
        ACK = '0'
        event, values = window.read()

        if event in (sg.WIN_CLOSED, 'Exit', "-ESCAPE-"):
            send_command('0')
            break

        elif event in ["-UPLOAD1-", "-UPLOAD2-", "-UPLOAD3-", "-UPLOAD4-", "-UPLOAD5-",
                       "-UPLOAD6-", "-UPLOAD7-", "-UPLOAD8-", "-UPLOAD9-", "-UPLOAD10-"]:
            window["-BACK-"].update(disabled=True)
            
            file_path = values["-FILE_PATH-"]
            if file_path:
                is_text_file = values["-TEXT-"]
                script_num = event[-2:] if event[-2:] != "0-" else event[-3:-1]
                command_char = script_num.replace("-", "")
                send_file_with_flag(command_char, file_path, is_text_file)
            
        elif event in ["-PLAY1-", "-PLAY2-", "-PLAY3-", "-PLAY4-", "-PLAY5-",
                       "-PLAY6-", "-PLAY7-", "-PLAY8-", "-PLAY9-", "-PLAY10-"]:
            window["-BACK-"].update(disabled=True)
            
            script_num = event[-2:] if event[-2:] != "0-" else "10"
            play_command = chr(ord('A') + int(script_num) - 1) if script_num != "10" else 'J'
            send_command(play_command)
            
            # Wait for ACK and handle responses
            start_time = time.time()
            while time.time() - start_time < 30:  # 30 second timeout
                window.refresh()
                receive_ack()
                if ACK and ACK != '0' and ACK.strip() != '':
                    break
                time.sleep(0.1)
            
            # Handle ACK responses
            if ACK in ['1', '2', '3', '4', '5', '6', '7', '8', '9', '10']:
                window['-OUTPUT-'].update(f"Script {ACK} executed successfully.\n", append=True)
                script_num = ACK if ACK != '10' else '10'
                window['Script Transferred'].update(f'Script {script_num} Executed')
            elif ACK == 'E':
                window['-OUTPUT-'].update("Error: Script execution failed.\n", append=True)
                window['Script Transferred'].update('Script Execution Failed')
            elif ACK == 'N':
                window['-OUTPUT-'].update("Error: Script not found or empty.\n", append=True)
                window['Script Transferred'].update('Script Not Found')
            else:
                window['-OUTPUT-'].update(f"Unexpected response: {ACK}\n", append=True)
                window['Script Transferred'].update('Unexpected Response')
        
        window["-BACK-"].update(disabled=False)
    window.close()


def send_angle(angle):
    send_data(str(angle).rjust(3, '0'))


def init_uart():
    """Initialize the threaded UART connection."""
    global threaded_serial, inChar
    
    threaded_serial = ThreadedSerial('COM7', baudrate=9600, timeout=1.0)
    
    # Set error callback
    def error_handler(error):
        print(f"Serial error: {error}")
    
    threaded_serial.set_error_callback(error_handler)
    
    # Connect
    if not threaded_serial.connect():
        print(f"Failed to connect: {threaded_serial.get_last_error()}")
        return False
    
    inChar = '0'
    return True


def send_data(data_str):
    """Send data string using threaded serial."""
    global threaded_serial
    if threaded_serial and threaded_serial.is_connected():
        threaded_serial.write_data(data_str)


def send_command(char):
    """Send single character command using threaded serial."""
    global threaded_serial
    if threaded_serial and threaded_serial.is_connected():
        threaded_serial.write_command(char)


def send_command_txt(char):
    """Send 16-bit value using threaded serial."""
    global threaded_serial
    if threaded_serial and threaded_serial.is_connected():
        threaded_serial.write_command_txt(char)


def command_encoder(data_str):
    translated_string = ""
    lines = data_str.split('\n')
    for line in lines:
        line = line.strip()
        if line:
            parts = line.split(' ', 1)
            command = parts[0]
            args = parts[1] if len(parts) > 1 else ""
            hex_value = command_dict.get(command)
            if hex_value is not None:
                opcode = hex(hex_value)[2:].zfill(2)  # Get the opcode in hex format
                hex_args = ''
                if args:
                    # Split the arguments by comma and convert each argument to hex format
                    hex_args_list = [hex(int(arg))[2:].zfill(2).upper() for arg in args.split(',')]
                    hex_args = ''.join(hex_args_list)  # Concatenate the hex arguments
                translated_string += opcode + hex_args + '\n'
    return translated_string


def receive_ack():
    """Receive acknowledgment using threaded serial."""
    global threaded_serial, ACK
    if threaded_serial and threaded_serial.is_connected():
        ack_data = threaded_serial.read_ack(timeout=1.0)
        if ack_data is not None:
            ACK = ack_data


def receive_data():
    """Receive line data using threaded serial."""
    global threaded_serial
    if threaded_serial and threaded_serial.is_connected():
        data = threaded_serial.read_line(timeout=1.0)
        if data is not None:
            return data.strip()
    return ""


def receive_data2():
    """Receive line data as bytes using threaded serial."""
    global threaded_serial
    if threaded_serial and threaded_serial.is_connected():
        data = threaded_serial.read_until_terminator(b'\n', timeout=1.0)
        if data is not None:
            print(data)
            return data
    return b""


def receive_char():
    """Receive character data using threaded serial."""
    global threaded_serial
    if threaded_serial and threaded_serial.is_connected():
        data = threaded_serial.read_line(timeout=1.0)
        if data is not None:
            return data
    return ""


def receive_calib():
    """Receive calibration data using threaded serial."""
    global threaded_serial
    if threaded_serial and threaded_serial.is_connected():
        data = threaded_serial.read_until_terminator(b'\n', timeout=1.0)
        if data is not None:
            return data
    return b""


def save_calibration_values(calibration_values):
    with open('calibration_values.csv', 'w') as file:
        for value in calibration_values:
            file.write(str(value) + '\n')


def expand_calibration_array(calibration_arr, new_length):
    if len(calibration_arr) == new_length:
        return calibration_arr
    
    expanded_arr = [0] * new_length
    original_length = len(calibration_arr)
    
    for i in range(new_length):
        # Map the new index to the corresponding position in the original array
        original_index = (i * (original_length - 1)) / (new_length - 1)
        
        # Use linear interpolation between adjacent values
        lower_index = int(original_index)
        upper_index = min(lower_index + 1, original_length - 1)
        
        if lower_index == upper_index:
            expanded_arr[i] = calibration_arr[lower_index]
        else:
            # Linear interpolation
            weight = original_index - lower_index
            expanded_arr[i] = (1 - weight) * calibration_arr[lower_index] + weight * calibration_arr[upper_index]
    
    return expanded_arr


def map_ldr_val_to_light_range(ldr_val):
    if os.path.exists('calibration_values.csv'):
        calibration_arr = []
        with open('calibration_values.csv', 'r') as file:
            for line in file:
                calibration_arr.append(float(line.strip()))
        average_ldr_value = ldr_val
    else:
        calibration_arr = [20.274, 20.205, 20.137, 20.068, 20.0, 19.932, 19.863, 19.795, 19.726, 19.658, 19.589, 19.521, 19.452, 19.384, 19.315, 19.247, 19.178, 19.11, 19.041, 18.973, 18.904, 18.836, 18.767, 18.699, 18.63, 18.562, 18.493, 18.425, 18.356, 18.288, 18.219, 18.151, 18.082, 18.014, 17.945, 17.877, 17.808, 17.74, 17.671, 17.603, 17.534, 17.466, 17.397, 17.329, 17.26, 17.192, 17.123, 17.055, 16.986, 16.918]
        average_ldr_value = ldr_val

    # Perform binary search on calibration array
    left = 0
    right = len(calibration_arr) - 1
    fitting_value = None

    while left <= right:
        mid = (left + right) // 2
        if calibration_arr[mid] == average_ldr_value:
            fitting_value = calibration_arr[mid]
            break
        elif calibration_arr[mid] > average_ldr_value:
            fitting_value = calibration_arr[mid]
            left = mid + 1
        else:
            fitting_value = calibration_arr[mid]
            right = mid - 1

    # Handle edge cases if the average LDR value is outside the range of the calibration values
    if fitting_value is None:
        if average_ldr_value < calibration_arr[-1]:
            fitting_value = calibration_arr[-1]
        elif average_ldr_value > calibration_arr[0]:
            fitting_value = calibration_arr[0]

    return 49 - calibration_arr.index(fitting_value)


def draw_scanner_map_lights(distances, lights, angles):
    # Define the layout of the PySimpleGUI window
    layout = [
        [sg.Canvas(key="-CANVAS-", size=(800, 800))]
    ]

    # Create the PySimpleGUI window
    window = sg.Window("Scanner Map", layout, finalize=True, resizable=True)

    # Calculate the center point
    center = (0, 0)

    # Create the figure and axis
    fig = plt.figure(figsize=(8, 8))  # Adjust the figsize for a larger plot
    ax = fig.add_subplot(111, polar=True)

    max_distance = max(distances)
    if max_distance == 0:
        max_distance = 50

    # Draw the radar lines with varying colors based on distance
    i = 0
    j = 0
    for distance, light, angle in zip(distances, lights, angles):
        # Convert the angle to radians
        rad_angle = math.radians(angle)

        # Determine the color based on distance
        if light > 0 and distance < 50:
            color = "yellow"
            ax.scatter(rad_angle, distance, color=color, s=50, edgecolors='black', # light insead of distance?
                       label="Light Source" if i == 0 else "")  # remove label?
            i += 1
        else:
            color = "black"
            ax.scatter(rad_angle, distance, color=color, s=10, label="Object" if j == 0 else "")  # remove label?
            j += 1
    plt.legend()  # remove?

    # Set the limits of the plot
    padding = max_distance * 0.1  # Add a 10% padding
    ax.set_ylim(0, max_distance + padding)
    ax.set_yticklabels([])  # Hide radial tick labels
    ax.set_xticklabels([])  # Hide angular tick labels

    radii = ax.get_yticks()
    for radius in radii[1:]:
        ax.text(0, radius, str(radius), ha='center', va='bottom', fontsize=8)

    # Set only the top spine visible
    ax.spines["polar"].set_visible(True)
    ax.spines["polar"].set_color("black")
    ax.spines["polar"].set_linewidth(0.5)
    ax.spines["polar"].set_position(("data", 0))

    # Remove the other spines
    for spine in ax.spines.values():
        if spine.spine_type != "polar":
            spine.set_visible(False)

    # Adjust the y-axis limits to zoom in on the angles
    ax.set_ylim(0, max_distance + padding * 0.3)

    # Modify the angle labels for better visibility
    ax.set_xticks(ax.get_xticks()[::2])
    ax.set_xticklabels([str(int(math.degrees(tick))) + "°" for tick in ax.get_xticks()])

    # Add bold lines for start and end angles
    start_angle = angles[0]-5
    end_angle = angles[-1]-5
    if start_angle != 0:
        ax.plot([math.radians(start_angle), math.radians(start_angle)], [0, max_distance], 'k-', linewidth=3)
        ax.text(math.radians(start_angle), max_distance + padding * 0.15, f"{start_angle}°", ha='center', va='center',
                fontweight='bold')
    if end_angle != 180:
        ax.plot([math.radians(end_angle), math.radians(end_angle)], [0, max_distance], 'k-', linewidth=3)
        ax.text(math.radians(end_angle), max_distance + padding * 0.15, f"{end_angle}°", ha='center', va='center',
                fontweight='bold')

    # Create the canvas and display the plot
    canvas_elem = window["-CANVAS-"]
    canvas = FigureCanvasTkAgg(fig, canvas_elem.TKCanvas)
    canvas.draw()
    canvas.get_tk_widget().pack(side="top", fill="both", expand=1)

    # Keep the window open until the user closes it
    while True:
        event, values = window.read()
        if event == sg.WIN_CLOSED:
            break

    window.close()
    plt.close(fig)


def draw_scanner_map(pos_arr):
    try:
        # Define the layout of the PySimpleGUI window
        layout = [
            [sg.Canvas(key="-CANVAS-", size=(800, 800))]
        ]

        # Create the PySimpleGUI window
        window = sg.Window("Scanner Map", layout, finalize=True, resizable=True)

        # Calculate the center point
        center = (0, 0)

        # Create the figure and axis
        fig = plt.figure(figsize=(8, 8))  # Adjust the figsize for a larger plot
        ax = fig.add_subplot(111, polar=True)
        
        if not pos_arr:
            window.close()
            plt.close(fig)
            return

        distances = [pos[0] for pos in pos_arr]
        angles = [pos[1] for pos in pos_arr]
        widths = [pos[2] for pos in pos_arr]

        max_distance = max(distances) if distances else 50
        if max_distance == 0:
            max_distance = 50

        # Normalize widths for color mapping
        max_width = max(widths) if widths else 1
        normalized_widths = [w / max_width for w in widths] if max_width > 0 else [0] * len(widths)

        # Create a colormap
        cmap = cm.get_cmap('viridis')

        # Draw the radar lines with varying colors based on width
        for distance, angle, width, norm_width in zip(distances, angles, widths, normalized_widths):
            # Convert the angle to radians
            rad_angle = math.radians(angle)

            # Determine the color based on width
            color = cmap(norm_width)

            # Plot the point
            ax.scatter(rad_angle, distance, color=color, s=100, edgecolors='black')

            # Add width annotation
            ax.text(rad_angle, distance + max_distance * 0.05, f"{width:.1f}", ha='center', va='bottom', fontsize=8)

        # Set the limits of the plot
        padding = max_distance * 0.1  # Add a 10% padding
        ax.set_ylim(0, max_distance + padding)
        ax.set_yticklabels([])  # Hide radial tick labels
        ax.set_xticklabels([])  # Hide angular tick labels

        # Add distance labels
        radii = ax.get_yticks()
        for radius in radii[1:]:
            ax.text(0, radius, str(radius), ha='center', va='bottom', fontsize=8)

        # Set only the top spine visible
        ax.spines["polar"].set_visible(True)
        ax.spines["polar"].set_color("black")
        ax.spines["polar"].set_linewidth(0.5)
        ax.spines["polar"].set_position(("data", 0))

        # Remove the other spines
        for spine in ax.spines.values():
            if spine.spine_type != "polar":
                spine.set_visible(False)

        # Adjust the y-axis limits to zoom in on the angles
        ax.set_ylim(0, max_distance + padding * 0.3)

        # Modify the angle labels for better visibility
        ax.set_xticks(ax.get_xticks()[::2])
        ax.set_xticklabels([str(int(math.degrees(tick))) + "°" for tick in ax.get_xticks()])

        # Create the canvas and display the plot
        canvas_elem = window["-CANVAS-"]
        canvas = FigureCanvasTkAgg(fig, canvas_elem.TKCanvas)
        canvas.draw()
        canvas.get_tk_widget().pack(side="top", fill="both", expand=1)

        # Keep the window open until the user closes it
        while True:
            event, values = window.read()
            if event == sg.WIN_CLOSED:
                break

        window.close()
        plt.close(fig)
        
    except Exception as e:
        print(f"Error creating plot: {e}")
        return


def get_distance_ratio(distance):
    """Calculate distance ratio for normalization."""
    if distance <= 10:
        return 1.0
    elif distance <= 30:
        return 0.8
    elif distance <= 50:
        return 0.6
    else:
        return 0.4


def main():
    global threaded_serial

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
    
    # Initialize threaded UART
    if not init_uart():
        sg.popup_error("Failed to initialize UART connection!")
        return
    
    send_command('Z')
    msp_calib_arr = []
    ldr_val = receive_data2()
    for i in ldr_val:
        msp_calib_arr.append((4 * i) / 292.0)
    #flash_expanded_LDR_calibrate_arr = expand_calibration_array(msp_calib_arr, 50)
    #save_calibration_values(flash_expanded_LDR_calibrate_arr)

    try:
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
    finally:
        # Clean up threaded serial connection
        if threaded_serial:
            threaded_serial.disconnect()
        window.close()


if __name__ == '__main__':
    command_dict = {
        "inc_lcd": 0x01,
        "dec_lcd": 0x02,
        "rra_lcd": 0x03,
        "set_delay": 0x04,
        "clear_lcd": 0x05,
        "servo_deg": 0x06,
        "servo_scan": 0x07,
        "sleep": 0x08
    }
    main()