import os
import sys
import csv
import serial
import threading
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QPushButton, QLabel,
    QVBoxLayout, QWidget, QFrame, QLineEdit, QHBoxLayout,
    QRadioButton, QGroupBox, QFileDialog, QTextEdit, QCheckBox,
    QMessageBox, QInputDialog
)
from PySide6.QtGui import QFont
from PySide6.QtCore import Qt, QTimer, QThread, Signal


def find_ports():
    """
    Scan all COM ports and return a list of those whose description
    mentions “Portenta” or “Arduino.” If none match, return an empty list.
    """
    import serial.tools.list_ports
    ports = []
    for p in serial.tools.list_ports.comports():
        desc = p.description.lower()
        if "portenta" in desc or "arduino" in desc:
            ports.append(p.device)
    return ports


def get_all_com_ports():
    """
    Return a list of all available COM-port device names (e.g. "COM3", "COM12", etc.).
    """
    import serial.tools.list_ports
    return [p.device for p in serial.tools.list_ports.comports()]


def is_port_connected(port_name):
    """
    Check whether the given port_name (e.g., "COM3") is currently present
    in the system's list of COM ports. Return True if found, False otherwise.
    """
    import serial.tools.list_ports
    return any(p.device == port_name for p in serial.tools.list_ports.comports())


class SerialWorker(QThread):
    data_received = Signal(str, str, str)
    stopped = Signal()
    open_error = Signal(str)  # Emits error message if serial port fails to open

    def __init__(self, port, baud, get_speed_func):
        super().__init__()
        self.port = port
        self.baud = baud
        self.get_speed = get_speed_func
        self._running = True

    def run(self):
        # Attempt to open the ADC serial port at exactly 1_000_000 baud
        try:
            self.ser = serial.Serial(self.port, self.baud, timeout=1)
            print(f"▶ [Worker] Opened {self.port} @ {self.baud} baud")
        except Exception as e:
            self.open_error.emit(str(e))
            self.stopped.emit()
            return

        # Main loop: read lines until stopped
        while self._running:
            try:
                raw = self.ser.readline()  # read up to '\n' or timeout=1s
                text = raw.decode("ascii", errors="ignore")
                if not text:
                    continue

                # Debug: print every raw line exactly as received (including '\r\n')
                print("⟶ RAW LINE:", repr(text))

                parts = text.strip().split(",")
                if len(parts) < 2:
                    print("   └─ ignored (did not split into ≥2 parts)")
                    continue

                t, v = parts[0], parts[1]
                speed = self.get_speed()
                self.data_received.emit(t, v, speed)
            except Exception as e:
                # Any decode/split error, keep looping
                print("⟶ Read error:", e)
                continue

        # Clean up
        try:
            self.ser.close()
        except Exception:
            pass
        self.stopped.emit()

    def stop(self):
        self._running = False


class MotorSerialSender:
    def __init__(self, port):
        self.port = port
        self.ser = None
        if self.port:
            try:
                # Motor uses 9600 baud
                self.ser = serial.Serial(self.port, 9600, timeout=1)
                print(f"▶ [Motor] Opened {self.port} @ 9600 baud")
            except Exception as e:
                print(f"❌ Error opening motor serial port ({self.port}): {e}")
                self.ser = None
        else:
            print("⚠ Motor port not provided")

    def send_command(self, motor, direction, distance):
        if self.ser:
            cmd = f"{motor} {direction} {distance:.2f}\n"
            self.ser.write(cmd.encode("utf-8"))
        else:
            print("⚠ Motor serial port not available or failed to open")


class ADCLoggerWindow(QWidget):
    def __init__(self, adc_port):
        super().__init__()
        self.adc_port = adc_port
        self.setWindowTitle("ADC Logger")
        self.resize(520, 580)

        # Buffer incoming data tuples
        self.data_buffer = []
        self.speed_value = None  # None → get_speed_value returns "N/A"

        # Add a counter label for debugging
        self.row_count = 0

        # UI elements
        main_layout = QVBoxLayout()
        self.timer_label = QLabel("Elapsed Time: 0.000 s")
        self.timer_label.setAlignment(Qt.AlignCenter)
        self.timer_label.setFont(QFont("Segoe UI", 12))
        main_layout.addWidget(self.timer_label)

        self.stop_time_display = QLabel("")
        self.stop_time_display.setAlignment(Qt.AlignCenter)
        self.stop_time_display.setFont(QFont("Segoe UI", 11))
        main_layout.addWidget(self.stop_time_display)

        # Show how many rows have been buffered so far
        self.counter_label = QLabel("Buffered rows: 0")
        self.counter_label.setAlignment(Qt.AlignCenter)
        self.counter_label.setFont(QFont("Segoe UI", 11))
        main_layout.addWidget(self.counter_label)

        control_group = QGroupBox("Logging Control Mode")
        control_layout = QVBoxLayout()
        self.manual_radio = QRadioButton("Manual Stop")
        self.timed_radio = QRadioButton("Stop After Time")
        self.manual_radio.setChecked(True)
        control_layout.addWidget(self.manual_radio)
        control_layout.addWidget(self.timed_radio)

        time_input_layout = QHBoxLayout()
        self.time_input = QLineEdit()
        self.time_input.setPlaceholderText("Time in seconds")
        self.time_input.setEnabled(False)
        self.time_enter_button = QPushButton("Enter")
        self.time_enter_button.setEnabled(False)
        self.time_enter_button.clicked.connect(self.set_stop_time)
        self.time_input.returnPressed.connect(self.set_stop_time)
        time_input_layout.addWidget(self.time_input)
        time_input_layout.addWidget(self.time_enter_button)
        control_layout.addLayout(time_input_layout)
        control_group.setLayout(control_layout)
        main_layout.addWidget(control_group)

        self.timed_radio.toggled.connect(self.time_input.setEnabled)
        self.timed_radio.toggled.connect(self.time_enter_button.setEnabled)

        speed_layout = QHBoxLayout()
        speed_label = QLabel("External Speed:")
        self.speed_input = QLineEdit()
        self.speed_input.setPlaceholderText("Enter speed value")
        self.speed_enter_button = QPushButton("Enter")
        self.speed_enter_button.clicked.connect(self.set_speed)
        self.speed_input.returnPressed.connect(self.set_speed)
        speed_layout.addWidget(speed_label)
        speed_layout.addWidget(self.speed_input)
        speed_layout.addWidget(self.speed_enter_button)
        main_layout.addLayout(speed_layout)

        self.speed_log = QTextEdit()
        self.speed_log.setReadOnly(True)
        self.speed_log.setPlaceholderText("Speed entry log...")
        self.speed_log.setFixedHeight(100)
        main_layout.addWidget(self.speed_log)

        self.stop_button = QPushButton("Stop Logging")
        self.stop_button.setStyleSheet("background-color: red; color: white; font-weight: bold;")
        self.stop_button.clicked.connect(self.stop_logging)
        main_layout.addWidget(self.stop_button)

        self.restart_button = QPushButton("Restart Logging")
        self.restart_button.setStyleSheet("background-color: green; color: white; font-weight: bold;")
        self.restart_button.clicked.connect(self.restart_logging)
        self.restart_button.hide()
        main_layout.addWidget(self.restart_button)

        self.setLayout(main_layout)

        # Internal state
        self.elapsed_time = 0.0
        self.timer = QTimer()
        self.timer.setInterval(100)
        self.timer.timeout.connect(self.update_timer)

        self.logging_active = False
        self.stop_time_value = None
        self.thread = None

        self.check_and_start()

    def get_speed_value(self):
        return str(self.speed_value) if (self.speed_value is not None) else "N/A"

    def check_and_start(self):
        # Verify ADC port is still present
        if not is_port_connected(self.adc_port):
            QMessageBox.critical(
                self,
                "No ADC Device",
                f"ADC Arduino ({self.adc_port}) is not connected.\nPlease reconnect and try again."
            )
            self.close()
            return

        self.start_logging()

    def start_logging(self):
        """
        Begin reading from serial and buffering data at 1 000 000 baud.
        """
        self.elapsed_time = 0.0
        self.logging_active = True
        self.data_buffer.clear()
        self.speed_value = None
        self.row_count = 0
        self.counter_label.setText("Buffered rows: 0")

        port = self.adc_port
        baud = 1_000_000  # ADC runs at 1 000 000 baud

        # Start the worker thread
        self.thread = SerialWorker(port, baud, self.get_speed_value)
        self.thread.data_received.connect(self.handle_data)
        self.thread.stopped.connect(self.on_thread_stopped)
        self.thread.open_error.connect(self.on_open_error)
        self.thread.start()

        # Start timer for elapsed‐time display
        self.timer.start()

    def update_timer(self):
        if not self.logging_active:
            return
        self.elapsed_time += 0.1
        self.timer_label.setText(f"Elapsed Time: {self.elapsed_time:.3f} s")
        if self.stop_time_value is not None and self.elapsed_time >= self.stop_time_value:
            self.stop_logging()

    def set_stop_time(self):
        try:
            self.stop_time_value = float(self.time_input.text())
            self.stop_time_display.setText(f"Stop Time: {self.stop_time_value:.3f} s")
            self.time_input.clear()
        except ValueError:
            self.stop_time_value = None
            self.stop_time_display.setText("")

    def set_speed(self):
        try:
            self.speed_value = float(self.speed_input.text())
            timestamp = f"{self.elapsed_time:.3f} s"
            self.speed_log.append(f"[{timestamp}] Speed set to: {self.speed_value}")
            self.speed_input.clear()
        except ValueError:
            self.speed_value = None

    def handle_data(self, t, v, s):
        """
        Whenever new data arrives:
        - Buffer it
        - Update the on‐screen counter
        - Print a debug line to the console
        """
        self.data_buffer.append((t, v, s))
        self.row_count += 1
        self.counter_label.setText(f"Buffered rows: {self.row_count}")

        # Debug print
        print(f"Received: time={t}, volt={v}, speed={s}  (buffered: {self.row_count})")

    def stop_logging(self):
        """
        When “Stop Logging” is clicked (or timed stop reached), stop thread & timer.
        """
        if not self.logging_active:
            return

        self.logging_active = False

        if self.timer.isActive():
            self.timer.stop()

        if self.thread and self.thread.isRunning():
            self.thread.stop()
            # on_thread_stopped() fires when thread actually ends

        self.stop_button.setEnabled(False)
        self.restart_button.show()

    def on_open_error(self, err_msg):
        """
        Handle failure to open ADC serial port.
        """
        QMessageBox.critical(
            self,
            "Serial Port Error",
            f"Failed to open ADC serial port ({self.adc_port}) at 1 000 000 baud:\n{err_msg}"
        )
        self.logging_active = False
        self.stop_button.setEnabled(False)
        self.restart_button.show()

    def on_thread_stopped(self):
        """
        Once the ADC thread fully stops, prompt for filename and write the CSV.
        """
        print("Thread has stopped. Buffer size =", len(self.data_buffer))
        file_name, _ = QFileDialog.getSaveFileName(
            self,
            "Save CSV File",
            "",
            "CSV Files (*.csv)"
        )
        if file_name:
            try:
                with open(file_name, "w", newline="") as f:
                    writer = csv.writer(f)
                    writer.writerow(["time_us", "voltage", "speed"])
                    for (t, v, s) in self.data_buffer:
                        writer.writerow([t, v, s])
                QMessageBox.information(self, "Saved", f"Data successfully saved to:\n{file_name}")
                print(f"CSV saved: {file_name}  (rows written: {len(self.data_buffer)})")
            except Exception as e:
                QMessageBox.critical(self, "File Error", f"Unable to write to '{file_name}': {e}")
        else:
            QMessageBox.warning(self, "Not Saved", "Logging stopped. Data was not saved (no filename given).")
            print("User canceled save. Buffer size was", len(self.data_buffer))

    def restart_logging(self):
        """
        Reset and start a fresh run: clear buffer, re-enable Stop, etc.
        """
        self.stop_time_display.setText("")
        self.stop_time_value = None
        self.speed_value = None
        self.speed_input.clear()
        self.time_input.clear()
        self.speed_log.clear()
        self.data_buffer.clear()

        self.row_count = 0
        self.counter_label.setText("Buffered rows: 0")

        self.restart_button.hide()
        self.stop_button.setEnabled(True)

        self.start_logging()

    def closeEvent(self, event):
        """
        If the user closes the window while logging is active, force a stop & save.
        """
        if self.logging_active:
            self.stop_logging()
            event.ignore()  # wait for on_thread_stopped() to finish saving
        else:
            event.accept()


class MotorControlWindow(QWidget):
    def __init__(self, motor_port):
        super().__init__()
        self.motor_port = motor_port

        # Immediately check port availability
        if not is_port_connected(self.motor_port):
            QMessageBox.critical(
                None,
                "No Motor Device",
                f"Motor Arduino ({self.motor_port}) is not connected.\nPlease reconnect and try again."
            )
            self.close()
            return

        self.motor_serial = MotorSerialSender(self.motor_port)
        self.setWindowTitle("Motor Control")
        self.resize(500, 400)

        layout = QVBoxLayout()

        self.motor_label = QLabel("Select Axis and Direction")
        self.motor_label.setAlignment(Qt.AlignCenter)
        self.motor_label.setFont(QFont("Segoe UI", 11))
        layout.addWidget(self.motor_label)

        self.same_distance_checkbox = QCheckBox("Use same distance for both motors")
        self.same_distance_checkbox.setChecked(True)
        layout.addWidget(self.same_distance_checkbox)

        input_layout = QHBoxLayout()
        self.distance_input = QLineEdit()
        self.distance_input.setPlaceholderText("Distance (cm)")
        self.enter_distance_button = QPushButton("Enter")
        self.enter_distance_button.clicked.connect(self.handle_distance_input)
        self.distance_input.returnPressed.connect(self.handle_distance_input)
        input_layout.addWidget(self.distance_input)
        input_layout.addWidget(self.enter_distance_button)
        layout.addLayout(input_layout)

        x_axis_layout = QHBoxLayout()
        x_label = QLabel("X-Axis (Motor A):")
        self.left_button = QPushButton("Left")
        self.right_button = QPushButton("Right")
        self.left_button.setCheckable(True)
        self.right_button.setCheckable(True)
        x_axis_layout.addWidget(x_label)
        x_axis_layout.addWidget(self.left_button)
        x_axis_layout.addWidget(self.right_button)
        layout.addLayout(x_axis_layout)

        z_axis_layout = QHBoxLayout()
        z_label = QLabel("Z-Axis (Motor B):")
        self.up_button = QPushButton("Up")
        self.down_button = QPushButton("Down")
        self.up_button.setCheckable(True)
        self.down_button.setCheckable(True)
        z_axis_layout.addWidget(z_label)
        z_axis_layout.addWidget(self.up_button)
        z_axis_layout.addWidget(self.down_button)
        layout.addLayout(z_axis_layout)

        self.output_label = QLabel("Command output will appear here")
        self.output_label.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.output_label)

        self.setLayout(layout)

    def handle_distance_input(self):
        try:
            distance = float(self.distance_input.text())
        except ValueError:
            self.output_label.setText("Invalid distance.")
            return

        active = []
        if self.left_button.isChecked():
            active.append(("A", "R"))
        if self.right_button.isChecked():
            active.append(("A", "F"))
        if self.up_button.isChecked():
            active.append(("B", "F"))
        if self.down_button.isChecked():
            active.append(("B", "R"))

        if not active:
            self.output_label.setText("Select direction first.")
            return

        outputs = []
        if self.same_distance_checkbox.isChecked():
            for motor, direction in active:
                self.motor_serial.send_command(motor, direction, distance)
                if motor == "A":
                    duration = distance * (25000.0 / 0.75)
                else:
                    duration = distance * (100000.0 / 1.75)
                outputs.append(f"Motor {motor} {direction} {distance:.2f} cm → {duration/1000:.2f} s")
        else:
            for motor, direction in active:
                dist_text, ok = QInputDialog.getDouble(
                    self,
                    f"Distance for Motor {motor}",
                    "Enter distance (cm):",
                    1.0,
                    0.01,
                    100.0,
                    2
                )
                if ok:
                    self.motor_serial.send_command(motor, direction, dist_text)
                    if motor == "A":
                        duration = dist_text * (25000.0 / 0.75)
                    else:
                        duration = dist_text * (100000.0 / 1.75)
                    outputs.append(f"Motor {motor} {direction} {dist_text:.2f} cm → {duration/1000:.2f} s")

        self.output_label.setText("\n".join(outputs))
        self.distance_input.clear()


class MainWindow(QMainWindow):
    def __init__(self, adc_port, motor_port):
        super().__init__()
        self.adc_port = adc_port
        self.motor_port = motor_port

        self.setWindowTitle("Arduino Control Panel")
        self.setFixedSize(420, 320)

        layout = QVBoxLayout()
        layout.setContentsMargins(40, 30, 40, 30)
        layout.setSpacing(20)

        self.status_label = QLabel("Select a mode")
        self.status_label.setAlignment(Qt.AlignCenter)
        self.status_label.setFont(QFont("Segoe UI", 14))

        self.adc_button = QPushButton("Start ADC Logger")
        self.motor_button = QPushButton("Motor Control")

        button_style = """
        QPushButton {
            background-color: #3498db;
            color: white;
            font-weight: bold;
            border-radius: 10px;
            padding: 10px;
        }
        QPushButton:hover {
            background-color: #2980b9;
        }
        """

        for btn in [self.adc_button, self.motor_button]:
            btn.setMinimumHeight(45)
            btn.setFont(QFont("Segoe UI", 11))
            btn.setStyleSheet(button_style)

        self.adc_button.clicked.connect(self.start_adc_logger)
        self.motor_button.clicked.connect(self.open_motor_control)

        layout.addWidget(self.status_label)
        layout.addWidget(self.adc_button)
        layout.addWidget(self.motor_button)

        card = QFrame()
        card.setStyleSheet("""
        QFrame {
            background-color: #f9f9f9;
            border: 1px solid #cccccc;
            border-radius: 12px;
        }
        """)
        card.setLayout(layout)

        outer = QVBoxLayout()
        outer.addStretch()
        outer.addWidget(card)
        outer.addStretch()

        container = QWidget()
        container.setLayout(outer)
        self.setCentralWidget(container)

    def start_adc_logger(self):
        # Check if ADC port is still connected
        if not is_port_connected(self.adc_port):
            QMessageBox.critical(
                self,
                "No ADC Device",
                f"ADC Arduino ({self.adc_port}) is not connected.\nPlease reconnect and try again."
            )
            return

        self.status_label.setText("ADC Logger mode (active)")
        self.adc_window = ADCLoggerWindow(self.adc_port)
        self.adc_window.show()

    def open_motor_control(self):
        # Check if Motor port is still connected
        if not is_port_connected(self.motor_port):
            QMessageBox.critical(
                self,
                "No Motor Device",
                f"Motor Arduino ({self.motor_port}) is not connected.\nPlease reconnect and try again."
            )
            return

        self.status_label.setText("Motor Control mode (active)")
        self.motor_window = MotorControlWindow(self.motor_port)
        self.motor_window.show()


if __name__ == "__main__":
    # 1) Create the QApplication first
    app = QApplication(sys.argv)

    # 2) Discover “automatched” and all COM ports
    matched = find_ports()          # Ports whose description contains “Portenta” or “Arduino”
    all_ports = get_all_com_ports() # Every COM port currently available

    # 3) Ask user to pick “ADC Arduino”
    adc_default_index = 0
    if matched:
        adc_choices = matched + [p for p in all_ports if p not in matched]
    else:
        adc_choices = all_ports[:]

    adc_item, ok = QInputDialog.getItem(
        None,
        "Select ADC Device",
        "Choose the COM port for your ADC Arduino:",
        adc_choices,
        current=adc_default_index,
        editable=False
    )
    if not ok or not adc_item:
        print("❌ ADC port selection cancelled.")
        sys.exit(1)

    # 4) Ask user to pick “Motor Arduino” (excluding the one chosen for ADC)
    remaining_ports = [p for p in all_ports if p != adc_item]
    motor_choices = []
    for m in matched:
        if m != adc_item and m in all_ports:
            motor_choices.append(m)
    motor_choices += [p for p in remaining_ports if p not in motor_choices]

    motor_item, ok2 = QInputDialog.getItem(
        None,
        "Select Motor Device",
        "Choose the COM port for your Motor Arduino:",
        motor_choices,
        current=0,
        editable=False
    )
    if not ok2 or not motor_item:
        print("❌ Motor port selection cancelled.")
        sys.exit(1)

    ADC_PORT = adc_item
    MOTOR_PORT = motor_item

    print(f"▶ ADC Arduino on: {ADC_PORT}")
    print(f"▶ Motor Arduino on: {MOTOR_PORT}")

    # 5) Show the main window
    window = MainWindow(ADC_PORT, MOTOR_PORT)
    window.show()

    # 6) Start the Qt event loop
    sys.exit(app.exec())
