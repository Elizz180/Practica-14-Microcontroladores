from machine import Pin, PWM
import time

# ========== CONSTANTES ==========
VERDE_T = 3
AMARILLO_T = 2
PEATON_T = 11

EST_NORMAL_S2_VERDE = 0
EST_NORMAL_S2_AMARILLO = 1
EST_NORMAL_S3_VERDE = 2
EST_NORMAL_S3_AMARILLO = 3
EST_PEATON = 4

# ========== SEMÁFOROS VEHICULARES ==========
S2_R = Pin(0, Pin.OUT)
S2_A = Pin(1, Pin.OUT)
S2_V = Pin(2, Pin.OUT)

S3_R = Pin(3, Pin.OUT)
S3_A = Pin(4, Pin.OUT)
S3_V = Pin(5, Pin.OUT)

# ========== PEATONALES ==========
# S2
P2_G = Pin(6, Pin.OUT)   # Verde peatonal S2
P2_R = Pin(8, Pin.OUT)   # Rojo peatonal S2
# S3
P3_G = Pin(9, Pin.OUT)   # Verde peatonal S3
P3_R = Pin(10, Pin.OUT)  # Rojo peatonal S3

# ========== PULSADORES  ==========
BOTON_S2 = Pin(13, Pin.IN, Pin.PULL_UP)   # Botón S2 en GP13
BOTON_S3 = Pin(12, Pin.IN, Pin.PULL_UP)   # Botón S3 en GP12

# ========== BUZZERS ==========
BUZZER_PASIVO = PWM(Pin(7, Pin.OUT))
BUZZER_PASIVO.freq(2000)
BUZZER_PASIVO.duty_u16(0)

BUZZER_ACTIVO = Pin(11, Pin.OUT)
BUZZER_ACTIVO.value(0)

def buzzer_on_pasivo():
    BUZZER_PASIVO.duty_u16(32768)
def buzzer_off_pasivo():
    BUZZER_PASIVO.duty_u16(0)
def buzzer_on_activo():
    BUZZER_ACTIVO.value(1)
def buzzer_off_activo():
    BUZZER_ACTIVO.value(0)

# ========== DISPLAYS 7 SEGMENTOS ==========
# Segmentos compartidos (a b c d e f g)
SEG_PINS = [
    Pin(16, Pin.OUT),  # a
    Pin(17, Pin.OUT),  # b
    Pin(18, Pin.OUT),  # c
    Pin(19, Pin.OUT),  # d
    Pin(20, Pin.OUT),  # e
    Pin(21, Pin.OUT),  # f
    Pin(22, Pin.OUT)   # g
]

# Cátodos intercambiados: S2 usa GP14,15 ; S3 usa GP26,27
CATHODE_S2 = [Pin(14, Pin.OUT), Pin(15, Pin.OUT)]   # S2 decenas, unidades
CATHODE_S3 = [Pin(26, Pin.OUT), Pin(27, Pin.OUT)]   # S3 decenas, unidades

# Mapa de segmentos para dígitos 0-9
SEGMENT_MAP = [
    0b00111111, 0b00000110, 0b01011011, 0b01001111,
    0b01100110, 0b01101101, 0b01111101, 0b00000111,
    0b01111111, 0b01101111
]
BLANK = 0

# Variables para control de multiplexado
display_values = [-1, -1, -1, -1]  # [S2_dec, S2_un, S3_dec, S3_un]
active_cathodes = []               # Lista de cátodos activos (solo los del peatón actual)
display_actual = 0                 # Índice dentro de active_cathodes
ultimo_cambio_display_ms = 0

def apagar_todos_los_catodos():
    for c in CATHODE_S2 + CATHODE_S3:
        c.value(1)

def poner_segmentos(mascara):
    for i in range(7):
        if (mascara >> i) & 1:
            SEG_PINS[i].value(1)
        else:
            SEG_PINS[i].value(0)

def mostrar_digito_seguro(digito, cathodes, idx):
    # Apagar todos los cátodos de este par
    for c in cathodes:
        c.value(1)
    poner_segmentos(BLANK)
    time.sleep_us(500)  # antes 100
    if 0 <= digito <= 9:
        poner_segmentos(SEGMENT_MAP[digito])
    else:
        poner_segmentos(BLANK)
    cathodes[idx].value(0)   # Encender solo el display correspondiente

def multiplexar_displays():
    global display_actual, ultimo_cambio_display_ms
    ahora = time.ticks_ms()
    if time.ticks_diff(ahora, ultimo_cambio_display_ms) >= 10 and active_cathodes:
        ultimo_cambio_display_ms = ahora
        # Determinar qué par de cátodos y qué dígito mostrar
        if active_cathodes is CATHODE_S2:
            # Mostrar S2 decenas o unidades
            digito = display_values[display_actual]  # 0 o 1
            mostrar_digito_seguro(digito, CATHODE_S2, display_actual)
        else:  # CATHODE_S3
            digito = display_values[2 + display_actual]  # 2 o 3
            mostrar_digito_seguro(digito, CATHODE_S3, display_actual)
        display_actual = (display_actual + 1) % 2

# ========== VARIABLES DE ESTADO ==========
estado_actual = EST_NORMAL_S2_VERDE
inicio_estado_ms = time.ticks_ms()
solicitud_peatonal = None
peatonal_activo = None
contador_peatonal = 0
ultimo_beep_ms = 0
estado_buzzer = False
beep_activo = False

def apagar_vehiculares():
    S2_R.value(0); S2_A.value(0); S2_V.value(0)
    S3_R.value(0); S3_A.value(0); S3_V.value(0)

def apagar_peatonales():
    P2_R.value(0); P2_G.value(0)
    P3_R.value(0); P3_G.value(0)

def poner_vehicular(r2, a2, v2, r3, a3, v3):
    S2_R.value(r2); S2_A.value(a2); S2_V.value(v2)
    S3_R.value(r3); S3_A.value(a3); S3_V.value(v3)

def poner_peatonal(quien, rojo=True, verde=False):
    if quien == 'S2':
        P2_R.value(1 if rojo else 0)
        P2_G.value(1 if verde else 0)
        P3_R.value(1); P3_G.value(0)
    else:
        P3_R.value(1 if rojo else 0)
        P3_G.value(1 if verde else 0)
        P2_R.value(1); P2_G.value(0)

def actualizar_buzzer(ahora_ms, on_ms, off_ms, activo, tipo):
    if not activo:
        return False
    global estado_buzzer, ultimo_beep_ms
    if estado_buzzer:
        if time.ticks_diff(ahora_ms, ultimo_beep_ms) >= on_ms:
            estado_buzzer = False
            ultimo_beep_ms = ahora_ms
            if tipo == 'pasivo':
                buzzer_off_pasivo()
            else:
                buzzer_off_activo()
    else:
        if time.ticks_diff(ahora_ms, ultimo_beep_ms) >= off_ms:
            estado_buzzer = True
            ultimo_beep_ms = ahora_ms
            if tipo == 'pasivo':
                buzzer_on_pasivo()
            else:
                buzzer_on_activo()
    return True

def actualizar_display_desde_tiempos():
    global display_values, active_cathodes
    # Apagar todos primero
    display_values = [-1, -1, -1, -1]
    if peatonal_activo == 'S2' and contador_peatonal >= 0:
        valor = contador_peatonal
        decenas = valor // 10 if valor >= 10 else -1
        unidades = valor % 10
        display_values[0] = decenas
        display_values[1] = unidades
        active_cathodes = CATHODE_S2
    elif peatonal_activo == 'S3' and contador_peatonal >= 0:
        valor = contador_peatonal
        decenas = valor // 10 if valor >= 10 else -1
        unidades = valor % 10
        display_values[2] = decenas
        display_values[3] = unidades
        active_cathodes = CATHODE_S3
    else:
        active_cathodes = []   # ningún display encendido

# ========== INICIALIZACIÓN ==========
apagar_vehiculares()
apagar_peatonales()
S2_R.value(1)
S3_R.value(1)
time.sleep(1)

apagar_todos_los_catodos()
poner_segmentos(BLANK)

estado_actual = EST_NORMAL_S2_VERDE
inicio_estado_ms = time.ticks_ms()
print("Sistema iniciado. S2 verde, S3 rojo")

# ========== BUCLE PRINCIPAL ==========
while True:
    ahora = time.ticks_ms()
    transcurrido = time.ticks_diff(ahora, inicio_estado_ms) / 1000.0

    # Detectar pulsadores solo en modo normal
    if estado_actual in (EST_NORMAL_S2_VERDE, EST_NORMAL_S2_AMARILLO,
                         EST_NORMAL_S3_VERDE, EST_NORMAL_S3_AMARILLO):
        if solicitud_peatonal is None:
            if BOTON_S2.value() == 0:
                solicitud_peatonal = 'S2'
                print("Solicitud cruce S2")
            elif BOTON_S3.value() == 0:
                solicitud_peatonal = 'S3'
                print("Solicitud cruce S3")

    # Máquina de estados
    if estado_actual == EST_NORMAL_S2_VERDE:
        poner_vehicular(0,0,1, 1,0,0)
        poner_peatonal('S2', rojo=True)
        if transcurrido >= VERDE_T:
            estado_actual = EST_NORMAL_S2_AMARILLO
            inicio_estado_ms = ahora
            print("S2: Verde -> Amarillo")

    elif estado_actual == EST_NORMAL_S2_AMARILLO:
        poner_vehicular(0,1,0, 1,0,0)
        if transcurrido >= AMARILLO_T:
            poner_vehicular(1,0,0, 1,0,0)
            if solicitud_peatonal == 'S2':
                peatonal_activo = 'S2'
                estado_actual = EST_PEATON
                contador_peatonal = PEATON_T
                poner_peatonal('S2', rojo=False, verde=True)
                beep_activo = True
                ultimo_beep_ms = ahora
                estado_buzzer = False
                actualizar_display_desde_tiempos()
                print("Modo peatón S2 - 11s")
                solicitud_peatonal = None
            else:
                estado_actual = EST_NORMAL_S3_VERDE
                inicio_estado_ms = ahora
                print("S2 rojo, S3 verde")

    elif estado_actual == EST_NORMAL_S3_VERDE:
        poner_vehicular(1,0,0, 0,0,1)
        poner_peatonal('S3', rojo=True)
        if transcurrido >= VERDE_T:
            estado_actual = EST_NORMAL_S3_AMARILLO
            inicio_estado_ms = ahora
            print("S3: Verde -> Amarillo")

    elif estado_actual == EST_NORMAL_S3_AMARILLO:
        poner_vehicular(1,0,0, 0,1,0)
        if transcurrido >= AMARILLO_T:
            poner_vehicular(1,0,0, 1,0,0)
            if solicitud_peatonal == 'S3':
                peatonal_activo = 'S3'
                estado_actual = EST_PEATON
                contador_peatonal = PEATON_T
                poner_peatonal('S3', rojo=False, verde=True)
                beep_activo = True
                ultimo_beep_ms = ahora
                estado_buzzer = False
                actualizar_display_desde_tiempos()
                print("Modo peatón S3 - 11s")
                solicitud_peatonal = None
            else:
                estado_actual = EST_NORMAL_S2_VERDE
                inicio_estado_ms = ahora
                print("S3 rojo, S2 verde")

    elif estado_actual == EST_PEATON:
        poner_vehicular(1,0,0, 1,0,0)
        if peatonal_activo == 'S2':
            beep_activo = actualizar_buzzer(ahora, 500, 500, beep_activo, 'pasivo')
            buzzer_off_activo()
        else:
            beep_activo = actualizar_buzzer(ahora, 500, 500, beep_activo, 'activo')
            buzzer_off_pasivo()

        if transcurrido >= 1.0:
            contador_peatonal -= 1
            inicio_estado_ms = ahora
            if contador_peatonal >= 0:
                actualizar_display_desde_tiempos()
                print(f"Peatón: {contador_peatonal}s restantes")
            else:
                beep_activo = False
                buzzer_off_pasivo()
                buzzer_off_activo()
                poner_peatonal(peatonal_activo, rojo=True, verde=False)
                # Apagar todos los displays
                display_values = [-1, -1, -1, -1]
                active_cathodes = []
                apagar_todos_los_catodos()
                if peatonal_activo == 'S2':
                    estado_actual = EST_NORMAL_S2_VERDE
                    print("Fin peatón S2 -> reanuda S2 verde")
                else:
                    estado_actual = EST_NORMAL_S3_VERDE
                    print("Fin peatón S3 -> reanuda S3 verde")
                inicio_estado_ms = ahora
                continue
        else:
            if not beep_activo and contador_peatonal > 0:
                beep_activo = True
                ultimo_beep_ms = ahora
                estado_buzzer = False

    multiplexar_displays()
    time.sleep_ms(10)

