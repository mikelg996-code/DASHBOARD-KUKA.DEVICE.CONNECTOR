# -*- coding: utf-8 -*-
"""
Created on Tue May 27 16:23:55 2025

@author: Mikel
"""

import os
import time
from opcua import Client
from openpyxl import Workbook, load_workbook

# ===================== CONFIGURACIÓN =====================
USAR_EXCEL = True
DEBUG = True

# ARCHIVOS
base_path = os.path.dirname(os.path.abspath(__file__))
archivo_resultados = os.path.join(base_path, "KDC_GOTAS.xlsx")
sheet_name = "VALORES"  # hoja única

# OPC-UA
opc_url = "opc.tcp://192.168.106.151:4840"
addr_vspin = "ns=8;s=ns=7%3Bi=5004??krlvar:/R1/System/$CONFIG#sensor"

# Señales a exportar (X, Y, VEL, VEL_CP)  <--- 4 COLUMNAS POR ENSAYO
export = {
    "X_MED":      "ns=8;s=ns=7%3Bi=5004??krlvar:/System/R1#$POS_ACT_MES.CartesianCoordinates.X",
    "Y_MED":      "ns=8;s=ns=7%3Bi=5004??krlvar:/System/R1#$POS_ACT_MES.CartesianCoordinates.Y",
    "X":    "ns=8;s=ns=7%3Bi=5004??krlvar:/System/R1#$POS_ACT.CartesianCoordinates.X",
    "Y":    "ns=8;s=ns=7%3Bi=5004??krlvar:/System/R1#$POS_ACT.CartesianCoordinates.Y",
    "VEL":    "ns=8;s=ns=7%3Bi=5004??krlvar:/System/R1#$VEL_ACT",
}

# Parámetros de sondeo
PAUSA_POLL_VSPIN_IDLE = 0.01   # s entre polls cuando NO se está grabando
PAUSA_MUESTREO_SIGNALS = 0.00  # s entre lecturas durante grabación

# Prefijo de columnas por sesión
COL_PREFIX = "GRAB"  # GRAB1_X, GRAB1_Y, GRAB1_VEL, GRAB1_VEL_CP; luego GRAB2_...

# ===================== Helpers Excel =====================
def _ensure_sheet(path, sheet):
    """Crea el fichero/hoja si no existe."""
    if os.path.exists(path):
        wb = load_workbook(path)
    else:
        wb = Workbook()
    if sheet not in wb.sheetnames:
        wb.create_sheet(title=sheet)
        # si el libro es nuevo, la hoja por defecto 'Sheet' sobra
        if "Sheet" in wb.sheetnames and len(wb.sheetnames) > 1:
            del wb["Sheet"]
    wb.save(path)
    wb.close()

def _write_columns_block(path, sheet, col_start_1based, headers, columns):
    """
    Escribe un bloque de varias columnas contiguas:
      - headers: lista de nombres (p.ej. ["GRAB1_X","GRAB1_Y","GRAB1_VEL","GRAB1_VEL_CP"])
      - columns: lista de listas (cada sublista es la columna de datos)
      - col_start_1based: columna inicial (1-based) donde escribir el bloque
    No borra otras columnas.
    """
    wb = load_workbook(path)
    if sheet not in wb.sheetnames:
        ws = wb.create_sheet(title=sheet)
    else:
        ws = wb[sheet]

    for j, (hdr, data) in enumerate(zip(headers, columns)):
        col_idx = col_start_1based + j
        # Encabezado en fila 1
        ws.cell(row=1, column=col_idx, value=hdr)
        # Datos a partir de fila 2
        for i, val in enumerate(data, start=2):
            ws.cell(row=i, column=col_idx, value=val)

    wb.save(path)
    wb.close()

# ===================== LÓGICA PRINCIPAL =====================
client = Client(opc_url)
client.set_user("OpcUaOperator")
client.set_password("kuka")

try:
    client.connect()
    print("Conectado al servidor OPC UA")

    # Deja el Excel limpio en cada ejecución (opcional)
    if USAR_EXCEL and os.path.exists(archivo_resultados):
        try:
            os.remove(archivo_resultados)
            if DEBUG:
                print(f"Eliminado: {archivo_resultados}")
        except Exception as e:
            print(f"No se pudo eliminar {archivo_resultados}: {e}")

    if USAR_EXCEL:
        _ensure_sheet(archivo_resultados, sheet_name)

    # Nodos
    node_vspin = client.get_node(addr_vspin)

    # Prepara nodos para X, Y, VEL, VEL_CP (orden fijo)  <-- actualizado
    signals_order = ["X_MED", "Y_MED", "X", "Y", "VEL"]
    NUM_COLS_POR_SESION = len(signals_order)  # ahora = 5
    nodes_signals = [client.get_node(export[k]) for k in signals_order]

    # Estado inicial de Vspin
    try:
        vspin_prev = bool(client.get_values([node_vspin])[0])
    except Exception:
        vspin_prev = False

    grabando = False
    # buffers por señal, en el mismo orden que signals_order
    buffers = {k: [] for k in signals_order}
    sesion = 1  # contador de grabaciones; cada una ocupa 4 columnas  <-- actualizado
    

    print("Listo. Esperando flanco de subida de Vspin... (Ctrl+C para salir)")

    while True:
        # Leer Vspin
        try:
            vspin_val = bool(client.get_values([node_vspin])[0])
        except Exception as e:
            if DEBUG:
                print(f"Error leyendo: {e}")
            time.sleep(PAUSA_POLL_VSPIN_IDLE)
            continue

        flanco_subida = (not vspin_prev) and vspin_val
        flanco_bajada = vspin_prev and (not vspin_val)
        vspin_prev = vspin_val

        if flanco_subida and not grabando:
            # Iniciar grabación
            grabando = True
            for k in signals_order:
                buffers[k].clear()
            if DEBUG:
                print(f"[INICIO] Grabación {sesion}")

        if grabando:
            # Muestrear X, Y, VEL, VEL_CP mientras Vspin siga True  <-- actualizado
            try:
                valores = client.get_values(nodes_signals)  # [X, Y, VEL, VEL_CP]
            except Exception as e:
                if DEBUG:
                    print(f"Error leyendo señales: {e}")
                # 4 valores nulos para mantener longitud consistente  <-- actualizado
                valores = [None, None, None, None]

            # Añadir a buffers respetando el orden
            for k, v in zip(signals_order, valores):
                buffers[k].append(v)

            if flanco_bajada:
                # Terminar grabación y volcar al Excel (4 columnas contiguas)  <-- actualizado
                grabando = False
                
                if USAR_EXCEL:
                    # Columnas de salida para esta sesión: 4 columnas
                    # Sesión 1: col 1-4, sesión 2: 5-8, sesión 3: 9-12, ...
                    col_start = (sesion - 1) * NUM_COLS_POR_SESION + 1   # 1, 6, 11, ...
                    headers = [f"{COL_PREFIX}{sesion}_{k}" for k in signals_order]
                    columns = [buffers[k] for k in signals_order]
                    _write_columns_block(
                        archivo_resultados,
                        sheet_name,
                        col_start,
                        headers,
                        columns
                    )

                if DEBUG:
                    n_filas = len(buffers["X"])
                    print(
                        f"[FIN] Grabación {sesion} escrita: "
                        f"{n_filas} filas, columnas {col_start}-{col_start + 3}"
                    )

                # Siguiente sesión
                sesion += 1
                for k in signals_order:
                    buffers[k].clear()

            # Ritmo de muestreo durante grabación
            if PAUSA_MUESTREO_SIGNALS > 0:
                time.sleep(PAUSA_MUESTREO_SIGNALS)
        else:
            # Ritmo de poll cuando no se graba
            time.sleep(PAUSA_POLL_VSPIN_IDLE)

except KeyboardInterrupt:
    print("\nInterrupción del usuario. Saliendo...")

except Exception as e:
    print(f"Error general: {e}")

finally:
    try:
        client.disconnect()
    except Exception:
        pass
    print("Desconectado del servidor OPC UA")

