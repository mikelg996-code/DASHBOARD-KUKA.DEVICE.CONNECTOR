# -*- coding: utf-8 -*-
"""
Created on Tue Apr  8 09:17:56 2025

@author: Mikel
"""

# import eventlet
# eventlet.monkey_patch()  # Debe ir antes de cualquier otra importación

from flask import Flask, render_template, jsonify
from flask_socketio import SocketIO
import time
import numpy as np

from opcua import Client
import threading
import os
import re
import sys

# Lanza Tkinter en segundo plano
import interfaz_tkinter

app = Flask(__name__)
# socketio = SocketIO(app)
socketio = SocketIO(app, async_mode='threading')
# .............................................................................
# Eventos de sincronización
file_loaded_event = threading.Event()
cancel_event = threading.Event()
# Lanzar Tkinter en segundo plano
def lanzar_tkinter():
    interfaz_tkinter.iniciar_tkinter(file_loaded_event, cancel_event)
# .............................................................................
tkinter_thread = threading.Thread(target=lanzar_tkinter, daemon=True)
tkinter_thread.start()
print("Selecciona como quieres visualizar la pantalla...")
# .............................................................................
# Espera a que el usuario elija continuar o cierre la ventana
while not file_loaded_event.is_set() and not cancel_event.is_set():
    pass
# .............................................................................
# Verifica qué ocurrió
if cancel_event.is_set():
    print("Programa cancelado.")
    sys.exit()  # Cierra todo el proceso (puedes hacer clean-up adicional si lo necesitas)
# .............................................................................
# Si llega aquí, es porque se seleccionó un archivo correctamente
from interfaz_tkinter import file_path, opcion_elegida

print("Archivo cargado en:", file_path)
print("Visualización trayectorias:", opcion_elegida)


def get_piece_zone(file_path):
    # Obtener el nombre base del archivo (sin la extensión)
    piece_zone = os.path.splitext(os.path.basename(file_path))[0]
    return piece_zone

def read_commands_from_file(file_path):
    if not file_path:
        print("No se seleccionó ningún archivo.")
        return []

    with open(file_path, 'r') as file:
        commands = [line.strip() for line in file.readlines()]

    return commands

def parse_line(line, cmd_type):
    pattern = r'X (-?\d+\.?\d*), Y (-?\d+\.?\d*)'
    if cmd_type == 'LIN':
        matches = re.search(pattern, line)
        return (float(matches.group(1)), float(matches.group(2)))
    elif cmd_type == 'CIRC':
        matches = re.findall(pattern, line)
        return [(float(x), float(y)) for x, y in matches]

def parse_LIN(line, cmd_type):
    pattern = r'X (-?\d+\.?\d*), Y (-?\d+\.?\d*), Z (-?\d+\.?\d*), A (-?\d+\.?\d*), B (-?\d+\.?\d*), C (-?\d+\.?\d*)'
    matches = re.search(pattern, line)
    x = float(matches.group(1))
    y = float(matches.group(2))
    z = float(matches.group(3))
    a = float(matches.group(4))
    b = float(matches.group(5))
    c = float(matches.group(6))
    return {'X': x, 'Y': y, 'Z': z, 'A': a, 'B': b, 'C': c}

def calculate_circle_center(p1, p2, p3):
    A = np.array([
        [p1[0] - p2[0], p1[1] - p2[1]],
        [p1[0] - p3[0], p1[1] - p3[1]]
    ])
    
    B = np.array([
        (p1[0]**2 - p2[0]**2 + p1[1]**2 - p2[1]**2) / 2,
        (p1[0]**2 - p3[0]**2 + p1[1]**2 - p3[1]**2) / 2
    ])
    
    center = np.linalg.solve(A, B)
    return center

def calculate_angle(point, center):
    return np.arctan2(point[1] - center[1], point[0] - center[0])

def arc_length(radius, start_angle, end_angle, cambio_arco, sentido):
    
    if start_angle* end_angle < 0 and end_angle < 0 and sentido == 'Antihorario':
        end_angle += 2 * np.pi
        
    if cambio_arco:
        if start_angle > end_angle:
            end_angle += 2 * np.pi
    length = radius * (end_angle - start_angle)
    
    return np.abs(length), end_angle

def calcular_recta(p1, p2, desired_distance):
    # Calcular la distancia entre p1 y p2
    distance = np.sqrt((p2[0] - p1[0])**2 + (p2[1] - p1[1])**2)
    if distance <= desired_distance:
        lin_points = [p1,p2]
    else:
        # Determinar el número de puntos intermedios
        num_points = int(np.ceil(distance / desired_distance))
        # Generar puntos intermedios
        lin_points = [(p1[0] + j * (p2[0] - p1[0]) / num_points, p1[1] + j * (p2[1] - p1[1]) / num_points) for j in range(num_points + 1)]
    return lin_points

def sentido_recorrido(angulo_inicial, angulo_intermedio, angulo_final):
    # Ajustar los ángulos para asegurarse de que estén en el rango [0, 2*pi)
    angulo_inicial = angulo_inicial % (2 * np.pi)
    angulo_intermedio = angulo_intermedio % (2 * np.pi)
    angulo_final = angulo_final % (2 * np.pi)
    
    
    diferencia = (angulo_final - angulo_inicial) % (2 * np.pi)
    
    # Calcular la diferencia entre los ángulos
    diferencia1 = (angulo_intermedio - angulo_inicial) % (2 * np.pi)
    diferencia2 = (angulo_final - angulo_intermedio) % (2 * np.pi)
    
    # Determinar el sentido del recorrido
    if diferencia < np.pi:
        sentido_completo = "Antihorario"
    else:
        sentido_completo =  "Horario"
    #..........................................................................
    if diferencia1 < np.pi and diferencia2 < np.pi:
        sentido_interm = "Antihorario"
    else:
        sentido_interm = "Horario"
    #..........................................................................
    if sentido_completo != sentido_interm:
        cambio_sentido = True
    else:
        cambio_sentido = False
        
    return cambio_sentido, sentido_completo

def divide_arc3(start_angle, middle_angle, end_angle, radius, center, desired_distance):
    # Calcular la longitud del arco original
    cambiar_arco, sentido = sentido_recorrido(start_angle, middle_angle, end_angle)
    original_length, end_angle = arc_length(radius, start_angle, end_angle, cambiar_arco, sentido)
    
    # Calcular N para que la distancia entre los puntos sea menor que desired_distance
    N = np.ceil(original_length / desired_distance)
    
    if N < 1:
        N = 1  # Al menos debe haber un punto
    
    N = int(N)  # Convertir a entero
    
    'Asegurarse de que N sea PAR'
    if N % 2 != 0:
        N += 1
    
    angles = np.linspace(start_angle, end_angle, N+1)
    points = [(center[0] + radius * np.cos(angle), center[1] + radius * np.sin(angle)) for angle in angles]
    
    return points, N

def calcular_curva(p1, p2, p3, desired_distance):
    center = calculate_circle_center(p1, p2, p3)
    center = (center[0], center[1])
    radius = np.sqrt((p1[0] - center[0])**2 + (p1[1] - center[1])**2)
    angles = [calculate_angle(p, center) for p in [p1, p2, p3]]

    # Comprobar sentido de giro
    start_angle = angles[0]
    # print('start_angle: ',np.degrees(start_angle))
    middle_angle = angles[1]
    # print('middle_angle: ',np.degrees(middle_angle))
    end_angle = angles[2]
    # print('end_angle: ',np.degrees(end_angle))
    # sentido = sentido_recorrido(start_angle, middle_angle, end_angle)

    arc_points, N = divide_arc3(start_angle, middle_angle, end_angle, radius, center, desired_distance)
    
    return arc_points

def generate_segments(commands, desired_distance):
    all_points = []
    trayectoria_ampliada = []
    params = {}
    lista_alturas = []
    linea = True
    division_LIN = []
    segmentos = []
    for cmd in commands:
        cmd_type = cmd.split(' ')[0]
        if cmd_type == 'LIN':
            params = parse_LIN(cmd, cmd_type)
            all_points.append((params['X'], params['Y']))
            lista_alturas.append(params['Z'])
            segmentos.append(1)
            if linea:
                trayect_recta = 1
            else:
                trayect_recta = 0
            linea = True
            
                
        elif cmd_type == 'CIRC':
            points = parse_line(cmd, cmd_type)
            all_points.extend(points)
            lista_alturas.append(params['Z'])
            segmentos.append(2)
            linea = True
            trayect_recta = 0
        #......................................................................
        division_LIN.append(trayect_recta)
    
    'DIVISION CURVA O RECTA'
    new_trajectory_points = []
    ii = 0
    acum = 0
    for segmento in segmentos:
        acum = acum + segmento
        if ii ==0:
            pass
        #....................... 
        if ii>0:
            if segmento == 1:
                # print('Recta')
                recta_points = calcular_recta(all_points[acum-2],all_points[acum-1],desired_distance)
                new_trajectory_points.extend(recta_points)
                trayectoria_ampliada.append(recta_points)
            elif segmento == 2:
                # print('Curva')
                curva_points = calcular_curva(all_points[acum-3],all_points[acum-2],all_points[acum-1],desired_distance)
                new_trajectory_points.extend(curva_points)
                trayectoria_ampliada.append(curva_points)
        #.......................    
        ii += 1
    #..........................................................................   
    return new_trajectory_points, trayectoria_ampliada, params, lista_alturas









'Generar trayectoria de referencia'
tolerancia = 0.1 # mm
desired_distance = tolerancia 
#..............................................................................
piece_zone = get_piece_zone(file_path)
codigo = read_commands_from_file(file_path) # Leer comandos desde el archivo seleccionado

commands = []  # Lista para comandos que empiezan por LIN o CIRC
command_flags = []  # Array para marcar comandos
primer_comando = False
for cmd in codigo:
        cmd_type = cmd.split(' ')[0]
        if cmd_type == 'LIN' or cmd_type == 'CIRC':
            if primer_comando: 
                command_flags.append(1)  # Añadir 1 al array de marcas
            else:
                command_flags.append(0)
            commands.append(cmd)  # Añadir a la lista filtrada
            primer_comando = True
        else:
            command_flags.append(0)  # Añadir 1 al array de marcas
            
if not codigo:
    print("No hay comandos válidos para procesar.")
    quit()
#..............................................................................
new_trajectories, nuevos_segmentos, params, coord_z = generate_segments(commands, desired_distance)

# Definir un umbral de tolerancia para las diferencias entre las filas
tolerance = 1e-6
new_trajectories = np.array(new_trajectories)
# Comparar las filas consecutivas usando un umbral de tolerancia
mascaras = np.all(np.abs(new_trajectories[1:] - new_trajectories[:-1]) < tolerance, axis=1)
# mascaras = np.all(new_trajectories[1:] == new_trajectories[:-1], axis=1) # excluir filas repetidas

new_trajectories_norep = np.vstack([new_trajectories[0], new_trajectories[1:][~mascaras]])


# --- 1. Parametros configurables de la cinemática del robot ---

'************************   BASE   ************************'
'BASE - 1: Mesa rotatoria'
BASE_mesa = np.array([
        -1124.85803,     # X (mm)
        -1872.22278,     # Y (mm)
        -662.487671,     # Z (mm)
          1.3211633,     # A (grados)
       -0.164086103,     # B (grados)
       -0.135118902      # C (grados)
        ])

'BASE - 7: Sonda'
BASE_sonda = np.array([
         -236.170,     # X (mm)
          240.890,     # Y (mm)
          675.210,     # Z (mm)
          -45.685,     # A (grados)
            0.081,     # B (grados)
           -0.104      # C (grados)
        ])
'************************   TOOL   ************************'
'TOOL - VSPIN1000'
TOOL = np.array([
         334.596,      # X (mm)
           2.144,      # Y (mm)
         336.014,      # Z (mm)
        -179.342,      # A (grados)
         -89.942,      # B (grados)
          -0.341       # C (grados)
        ])

TOOL_length = 50 # Longitud de la herramienta en mm
# .............................................................................
TOOL_midpoint = TOOL.copy()
TOOL_midpoint[0] = TOOL[0]-TOOL_length # Restar longitud en la dirección del eje X del TOOL

'****************   Denavit-Hartenberg   ******************'
'NOMINALES'
dh_nominales =  np.array([
    (-90,     350,      0,      675),  # J1 [alpha, a, theta, d]
    (  0,    1150,    -90,        0),  # J2
    (-90,     -41,      0,        0),  # J3
    ( 90,       0,      0,     1000),  # J4
    (-90,       0,    180,        0),  # J5
    (  0,       0,      0,      240),  # J6
])

# --- 2. Funciones de Cinemática ---

def denavit(theta, d, a, alpha):
    """Función para calcular la matriz de transformación de Denavit-Hartenberg.
        (RADIANES)
    """
    return np.array([
        [np.cos(theta), -np.sin(theta) * np.cos(alpha),  np.sin(theta) * np.sin(alpha), a * np.cos(theta)],
        [np.sin(theta),  np.cos(theta) * np.cos(alpha), -np.cos(theta) * np.sin(alpha), a * np.sin(theta)],
        [0,              np.sin(alpha),                 np.cos(alpha),                d],
        [0,              0,                              0,                            1]
    ])

def rot_z(angle_deg):
    angle_rad = np.radians(angle_deg)
    return np.array([
        [np.cos(angle_rad), -np.sin(angle_rad), 0, 0],
        [np.sin(angle_rad),  np.cos(angle_rad), 0, 0],
        [0, 0, 1, 0],
        [0, 0, 0, 1]
    ])

def rot_x(angle_deg):
    angle_rad = np.radians(angle_deg)
    return np.array([
        [1, 0, 0, 0],
        [0, np.cos(angle_rad), -np.sin(angle_rad), 0],
        [0, np.sin(angle_rad),  np.cos(angle_rad), 0],
        [0, 0, 0, 1]
    ])

def rot_y(angle_deg):
    angle_rad = np.radians(angle_deg)
    return np.array([
        [np.cos(angle_rad), 0, np.sin(angle_rad), 0],
        [0, 1, 0, 0],
        [-np.sin(angle_rad), 0, np.cos(angle_rad), 0],
        [0, 0, 0, 1]
    ])

def translation(x, y, z):
    return np.array([
        [1, 0, 0, x],
        [0, 1, 0, y],
        [0, 0, 1, z],
        [0, 0, 0, 1]
    ])

def transformation_matrix(x, y, z, a, b, c):
    """Crea una matriz de transformación homogénea a partir de una traslación (x, y, z)
    y una rotación de Euler (a, b, c) en grados (A - Z, B - Y, C - X)"""
    T = translation(x, y, z)
    R = rot_z(a) @ rot_y(b) @ rot_x(c)
    return T @ R

def extract_euler_angles(T):
    """
    Extrae los ángulos de Euler (A, B, C) a partir de una matriz de transformación homogénea T
    bajo la convención ZYX (giro alrededor de Z, luego Y, luego X).
    """
    # Extraer componentes de la matriz de rotación
    r11, r12, r13 = T[0, :3]
    r21, r22, r23 = T[1, :3]
    r31, r32, r33 = T[2, :3]
    
    # Calcular sy para verificar singularidad
    sy = np.sqrt(r11**2 + r21**2)
    singular = sy < 1e-6

    if not singular:
        # Si no es singular, usar las ecuaciones estándar para ZYX
        A = np.arctan2(r21, r11)  # Rotación alrededor de Z
        B = np.arctan2(-r31, sy)  # Rotación alrededor de Y
        C = np.arctan2(r32, r33)  # Rotación alrededor de X
    else:
        # Caso singular (gimbal lock)
        A = np.arctan2(-r12, r22)
        B = np.arctan2(-r31, sy)
        C = 0  # No se puede determinar C en este caso

    # Convertir a grados
    A_deg = np.degrees(A)
    B_deg = np.degrees(B)
    C_deg = np.degrees(C)
    
    return A_deg, B_deg, C_deg

def direct_kinematic(joint_angles,dh_robot):
    
    # global A01, theta, alfa
    """Direct Kinematic.
    
    Calcula la cinematica directa
    """
    # Parámetros Denavit-Hartenberg del robot   
    alfa = np.radians(dh_robot[:,0]) # en radianes
    a = dh_robot[:,1]
    d = dh_robot[:,3]
    #--------------------------------------------------------------------------
    theta = [
        dh_robot[0,2]-joint_angles[0],         # theta1
        dh_robot[1,2]+joint_angles[1]+90,      # theta2
        dh_robot[2,2]+joint_angles[2]-90,      # theta3
        dh_robot[3,2]-joint_angles[3],         # theta4
        dh_robot[4,2]+joint_angles[4]+180,     # theta5
        dh_robot[5,2]-joint_angles[5]+180,     # theta6
        ]
    theta = np.radians(theta) # en radianes
    
    # Matrices de transformación homogénea entre sistemas de coordenadas consecutivos
    A01 = denavit(theta[0], d[0], a[0], alfa[0])
    A12 = denavit(theta[1], d[1], a[1], alfa[1])
    A23 = denavit(theta[2], d[2], a[2], alfa[2])
    A34 = denavit(theta[3], d[3], a[3], alfa[3])
    A45 = denavit(theta[4], d[4], a[4], alfa[4])
    A56 = denavit(theta[5], d[5], a[5], alfa[5])

    # Matriz de transformación del primer al último sistema de coordenadas
    A06 = A01 @ A12 @ A23 @ A34 @ A45 @ A56  # Producto matricial
    A05 = A01 @ A12 @ A23 @ A34 @ A45
    A04 = A01 @ A12 @ A23 @ A34 
    A03 = A01 @ A12 @ A23
    A02 = A01 @ A12 
    'extraer valores coordenadas'
    # X = A06[0,3]
    # Y = A06[1,3]
    # Z = A06[2,3]
    # A, B, C = extract_euler_angles(A06)
    
    return A01, A02, A03, A04, A05, A06

def extraer_coordenadas_cart(T_valores):
    
    X = T_valores[0,3]
    Y = T_valores[1,3]
    Z = T_valores[2,3]
    A, B, C = extract_euler_angles(T_valores)
    # coordenadas = np.array([X,Y,Z,A,B,C])
    coordenadas = np.array([X,Y,Z])
    
    return coordenadas

def calcular_puntos_cinematica_directa(BASE_mesa, BASE_sonda, TOOL, TOOL_midpoint, joint_trajectories_deg, dh_nominales):
    
    'BASE COORDENADAS'
    T_BASE_mesa = transformation_matrix(*BASE_mesa)
    T_BASE_sonda = transformation_matrix(*BASE_sonda)
    T_BASE = T_BASE_mesa @ T_BASE_sonda
    'extraer valores BASE'
    X_BASE = T_BASE[0,3]
    Y_BASE = T_BASE[1,3]
    Z_BASE = T_BASE[2,3]
    A_BASE, B_BASE, C_BASE = extract_euler_angles(T_BASE)
    BASE = np.array([X_BASE,Y_BASE,Z_BASE,A_BASE, B_BASE, C_BASE])
    'Tranformacion coordenadas'
    BASE_transformation = transformation_matrix(*BASE)
    BASE_transformation_inv = np.linalg.inv(BASE_transformation)
    TOOL_transformation = transformation_matrix(*TOOL)
    # TOOL_transformation_inv = np.linalg.inv(TOOL_transformation)
    TOOL_midpoint_transformation = transformation_matrix(*TOOL_midpoint)
    
    'cinematica directa'
    base_robot = np.array([0, 0, 0])
    # calculos
    T_1, T_2, T_3, T_4, T_5, T_flange = direct_kinematic(joint_trajectories_deg,dh_nominales)# pose robot FLANGE'
    T_TCP = T_flange @ TOOL_transformation # pose robot TCP'
    T_midpoint = T_flange @ TOOL_midpoint_transformation
    T_TCP_base = BASE_transformation_inv @ T_flange @ TOOL_transformation
    # extraer valores [X,Y,Z,A,B,C]
    eje12 = extraer_coordenadas_cart(T_1)
    eje23 = extraer_coordenadas_cart(T_2)
    eje34 = extraer_coordenadas_cart(T_3)
    eje45 = extraer_coordenadas_cart(T_4)
    eje56 = extraer_coordenadas_cart(T_5)
    flange = extraer_coordenadas_cart(T_flange)
    TCP = extraer_coordenadas_cart(T_TCP)
    midpoint = extraer_coordenadas_cart(T_midpoint)
    TCP_base = extraer_coordenadas_cart(T_TCP_base)
    # guardar valores
    extremo_eje1 = eje12
    extremo_eje2 = eje23
    extremo_eje3 = eje34
    extremo_eje4 = eje45
    extremo_eje5 = eje56
    extremo_flange = flange
    extremo_TCP = TCP
    midpoint_TCP = midpoint
    extremo_TCP_base = TCP_base


    posiciones = [
        base_robot,
        extremo_eje1,
        extremo_eje2,
        extremo_eje3,
        extremo_eje4,
        extremo_eje5,
        extremo_flange,
        extremo_TCP,
        midpoint_TCP,
        extremo_TCP_base
        ]
    
    return posiciones

# --- 3. Funciones de Cinemática ---


@app.route('/')
def index():
    try:
        if opcion_elegida == 'robot':
            pantalla = 'pantalla_robot.html'
        elif opcion_elegida == 'DH':
            pantalla = 'pantalla_dh.html'
        else:
            return "Opción no válida", 400
        return render_template(pantalla)
    except Exception as e:
        return f"Error al cargar la pantalla: {e}", 500
    

@socketio.on('connect')
def handle_connect():
    print('Pantalla actualizada')
    if file_loaded_event.is_set():
        try:
            coords_ref = np.round(new_trajectories_norep, 3).tolist()  # Redondeo a 3 decimales
            print(f"Enviando coordenadas: {coords_ref[:5]}...")  # Verifica los primeros 5 puntos          
            socketio.emit('trayectoria_referencia', {'coordenadas': coords_ref})
            print('Referencia cargada.')
            # file_loaded_event.clear() # Para que no se repita
        except Exception as e:
            print("Error al enviar la trayectoria de referencia:", e)
        # finally:
            # file_loaded_event.clear()  # Para que no se repita

@app.route('/estado_archivo')
def estado_archivo():
    return jsonify({
        'archivo_cargado': file_loaded_event.is_set(),
        'ruta_archivo': interfaz_tkinter.file_path,
        'visualizar_coord': interfaz_tkinter.opcion_elegida
    })

def enviar_datos():
    while True:
        valores = {}
        variables = {
            "POS_A1": "ns=8;s=ns=7%3Bi=5004??krlvar:/System/R1#$AXIS_ACT.A1",
            "POS_A2": "ns=8;s=ns=7%3Bi=5004??krlvar:/System/R1#$AXIS_ACT.A2",
            "POS_A3": "ns=8;s=ns=7%3Bi=5004??krlvar:/System/R1#$AXIS_ACT.A3",
            "POS_A4": "ns=8;s=ns=7%3Bi=5004??krlvar:/System/R1#$AXIS_ACT.A4",
            "POS_A5": "ns=8;s=ns=7%3Bi=5004??krlvar:/System/R1#$AXIS_ACT.A5",
            "POS_A6": "ns=8;s=ns=7%3Bi=5004??krlvar:/System/R1#$AXIS_ACT.A6",
            "VEL": "ns=8;s=ns=7%3Bi=5004??krlvar:/System/R1#$VEL_ACT",
            "VEL_TEO": "ns=8;s=ns=7%3Bi=5004??krlvar:/System/R1#$VEL.CP",
            "X": "ns=8;s=ns=7%3Bi=5004??krlvar:/System/R1#$POS_ACT.CartesianCoordinates.X", # [mm]
            "Y": "ns=8;s=ns=7%3Bi=5004??krlvar:/System/R1#$POS_ACT.CartesianCoordinates.Y", # [mm]
            "Z": "ns=8;s=ns=7%3Bi=5004??krlvar:/System/R1#$POS_ACT.CartesianCoordinates.Z", # [mm]
        }

        for nombre, nodo_variable in variables.items():
            try:
                nodo = client.get_node(nodo_variable)
                valores[nombre] = nodo.get_value()
            except Exception as e:
                if nombre == 'VEL_TEO':
                    valores[nombre] = 0
                else:
                    print(f"Error al leer {nombre}: {e}")
                    valores[nombre] = "ERROR"
        # .....................................................................
        datos_robot = np.array(list(valores.values()))
        if "ERROR" in datos_robot:
            continue  # Saltar este ciclo si hay datos inválidos
        articulaciones_robot = datos_robot[:6].astype(float)
        # .....................................................................
        puntos = calcular_puntos_cinematica_directa(BASE_mesa, BASE_sonda, TOOL, TOOL_midpoint, articulaciones_robot, dh_nominales)
        if opcion_elegida == 'robot':
            puntos[9] = np.round(np.array([datos_robot[8],datos_robot[9],datos_robot[10]]), 3).tolist() # sustituir valor calculado (nominal) por el del KDC
        # .....................................................................
        # print(f"Enviando coordenadas TCP: {np.round(puntos[7], 3).tolist()}...")  #
        socketio.emit('nuevos_datos', {
            'base_robot': np.round(puntos[0], 3).tolist(),
            'extremo_eje1': np.round(puntos[1], 3).tolist(),
            'extremo_eje2': np.round(puntos[2], 3).tolist(),
            'extremo_eje3': np.round(puntos[3], 3).tolist(),
            'extremo_eje4': np.round(puntos[4], 3).tolist(),
            'extremo_eje5': np.round(puntos[5], 3).tolist(),
            'flange': np.round(puntos[6], 3).tolist(),
            'tcp': np.round(puntos[7], 3).tolist(),
            'tcp_mid': np.round(puntos[8], 3).tolist(),
            'tcp_base': np.round(puntos[9], 3).tolist(),
            'avance': round(float(datos_robot[6]) * 1000, 3),
            'avance_obt': round(float(datos_robot[7]) * 1000, 3)
        })

        time.sleep(0.1)

if __name__ == '__main__':
    opc_url = "opc.tcp://192.168.106.151:4840"
    client = Client(opc_url)
    client.set_user("OpcUaOperator")
    client.set_password("kuka")

    try:
        client.connect()
        print("Conectado al servidor OPC UA")
        socketio.start_background_task(enviar_datos)
        # socketio.run(app, host='0.0.0.0', port=5000)
        socketio.run(app, host='0.0.0.0', port=5000, allow_unsafe_werkzeug=True)
    except Exception as e:
        print(f"Error: {e}")
    # finally:
    #     client.disconnect()
    #     print("Desconectado del servidor OPC UA")
    finally:
        # Verificar si el cliente OPC UA se ha desconectado
        if client.uaclient._uasocket and not client.uaclient._uasocket.socket:
            print("El cliente OPC UA se ha desconectado.")
        else:
            client.disconnect()
            print("Desconectado del servidor OPC UA")
    
    

