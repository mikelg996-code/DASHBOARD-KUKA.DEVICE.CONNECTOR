# -*- coding: utf-8 -*-
"""
Created on Wed Apr  9 14:46:14 2025

@author: Mikel
"""

import tkinter as tk
from tkinter import filedialog, messagebox
import sys
# import threading

# Variables compartidas
file_path = None
opcion_elegida = None

def seleccionar_archivo(label, boton_continuar):
    global file_path
    archivo = filedialog.askopenfilename(filetypes=[("SRC files", "*.src"), ("Text files", "*.txt")])
    if archivo:
        file_path = archivo
        label.config(text=archivo.split("/")[-1])  # Muestra solo el nombre del archivo
        boton_continuar.config(state="normal")  # Activa botón "Continuar"
    else:
        messagebox.showwarning("Selección cancelada", "No se seleccionó ningún archivo.")

def iniciar_tkinter(file_loaded_event, cancel_event):
    global file_path, opcion_elegida

    root = tk.Tk()
    root.title("Seleccionar archivo de trayectorias y opciones de visualización")
    root.geometry("500x200")
    root.resizable(False, False)

    # Variable local a la interfaz, pero se guarda el resultado globalmente
    opcion_seleccionada = tk.StringVar(value="")

    def continuar():
        nonlocal opcion_seleccionada
        global opcion_elegida
        if file_path:
            opcion_elegida = opcion_seleccionada.get()
            # print("Archivo seleccionado:", file_path)
            # print("Opción seleccionada:", opcion_elegida)
            file_loaded_event.set()
            root.destroy()
            
    def cerrar_ventana():
        if messagebox.askokcancel("Salir", "¿Seguro que quieres cerrar la ventana?"):
            cancel_event.set()     # Notifica que se canceló
            root.destroy()         # Cierra la ventana
            sys.exit()             # Termina el programa si no se maneja en otro hilo
    
    root.protocol("WM_DELETE_WINDOW", cerrar_ventana)
    
    # Frame para seleccionar archivo
    frame_archivo = tk.Frame(root)
    frame_archivo.pack(pady=10, padx=10, fill="x")

    boton_seleccionar = tk.Button(frame_archivo, text="Seleccionar archivo", command=lambda: seleccionar_archivo(label_archivo, boton_continuar))
    boton_seleccionar.pack(side="left")

    label_archivo = tk.Label(frame_archivo, text="Ningún archivo seleccionado", anchor="w")
    label_archivo.pack(side="left", padx=10, fill="x", expand=True)

    # Frame para las opciones
    frame_opciones = tk.Frame(root)
    frame_opciones.pack(pady=10, padx=10, fill="x")

    tk.Label(frame_opciones, text="¿Cómo quieres visualizar los movimientos del robot?").pack(anchor="w")
    tk.Radiobutton(frame_opciones, text="Coordenadas robot", variable=opcion_seleccionada, value="robot").pack(anchor="w")
    tk.Radiobutton(frame_opciones, text="Coordenadas DH nominal", variable=opcion_seleccionada, value="DH").pack(anchor="w")

    # Botón continuar (deshabilitado inicialmente)
    boton_continuar = tk.Button(root, text="Continuar", state="disabled", command=continuar)
    boton_continuar.pack(pady=10)

    root.mainloop()