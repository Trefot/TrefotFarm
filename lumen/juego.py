"""Todo lo que el bot sabe del juego: plantillas de pantalla y coordenadas fijas.

Las coordenadas son para la ventana de 554x960 (boton "Ajustar ventana") y son relativas
a la esquina superior izquierda de la ventana. Parte de las plantillas son de otro proyecto (MIT)
(licencia MIT) y viven en assets/imagenes.
"""

from lumen.vision import Plantilla

P = Plantilla

# ------------------------------------------------------------------- generales
cancelar = P("cancel.png")
menu_batalla = P("battle_menu.jpg")
empezar = P("start.png")
saltar = P("skip.png", "demonic_beasts/skip_masked.png", nombre="saltar")
usar_pocion = P("stamuse.png", nombre="usar_pocion")
pocion_stamina = P("stamina_pot.png")
reconectar = P("reconnect.png")
reiniciar_juego = P("restart.png")
# "Server request failed. Returning to the title screen." + OK: tras perder la conexion en el ciervo el bot se
# quedo 8 min delante (2026-11-25). Recorte propio de esa captura; el OK esta en SERVIDOR_FALLO_OK.
servidor_fallo = P("servidor_fallo.png")
SERVIDOR_FALLO_OK = (277, 549)
# Ruleta "SP DUNGEON AD BONUS" (actualizacion del 2026-11-27): sale sobre el RESULT de los tickets y el bot tocaba
# el RESULT de detras sin parar. Se cierra con la X roja; nunca se toca el boton del anuncio.
anuncio_ruleta = P("menu_2026/ad_bonus.png")
CERRAR_ANUNCIO = (482, 96)
cerrar = P("close.png")
atras = P("back.png")  # la flecha amarilla de volver, arriba a la izquierda
resultado = P("dailies/result.png")  # titulo "RESULT" (tickets de salto): se cierra tocandolo
pausa = P("pause.png")
rendirse = P("forfeit.png")
mano_bloqueada = P("skill_locked.png")
carga_taberna = P("tavern_loading_screen.png")
info_mision = P("dailies/quest_info.png")
# Sesion del juego (imagenes MIT): avisos de conexion, la pantalla de contrasena y la de
# servidor. En una prueba de Indura el juego cerro la sesion y el bot se quedo 6 min sin reconocer nada.
conexion_duplicada = P("duplicate_connection.png", "simultaneous_logins.png", nombre="conexion_duplicada")
conexion_caducada = P("connection_confirmation_expired.png")
contrasena = P("password.png")
# "Sync Data": tras el reinicio semanal el juego pide el codigo y la contrasena de la cuenta (2026-11-09).
# Eso lo hace el jugador, nunca el bot: se para y avisa al movil.
sync_data = P("sync_data.png")
servidor_global = P("global_server.png")
# Boton "Run Game" del lanzador de Netmarble (imagen MIT): para volver a abrir el juego si se cierra.
abrir_juego = P("run_game.png", "run_game_2.png", nombre="abrir_juego")
ok = P(
    "ok_buttons/ok_button.jpg",
    "ok_buttons/OK_save_party.png",
    "ok_buttons/ok_bird_defeat.png",
    "ok_buttons/fb_ok_button.png",
    "ok_buttons/ok_pvp_defeat.png",
    "ok_buttons/salvage_ok.png",
    "ok_buttons/bird_okay.png",
    "ok_buttons/finished_fight_ok.png",
    "ok_buttons/forfeit_fight_ok.png",
    "ok_buttons/demon_ok.jpg",
    "ok_buttons/dead_ok.jpg",
    "ok_buttons/kicked_ok.png",
    "ok_buttons/ok_maintenance.png",
    nombre="ok",
)

# ---------------------------------------------------------- bestias demoniacas
# Menu Battle nuevo (actualizacion del 2026-11-27): las bestias estan en la pestana Weekly, casilla "Demonic Beast Battle"
nido_criaturas = P("demonic_beasts/creature_nest.png", "menu_2026/demonic_beast.png", nombre="nido_criaturas")
pestana_weekly = P("menu_2026/pestana_weekly.png")  # "Weekly" sin elegir (si ya esta elegida no coincide)
# "Daily" sin elegir (sin la insignia roja, que se va al acabar las diarias). El juego recuerda la ultima pestana: tras
# las bestias el menu se abre en Weekly y Death Match no se ve (el usuario, 2026-12-01)
pestana_daily = P("menu_2026/pestana_daily.png")
pantalla_bestias = P("demonic_beasts/demonic_beast_battle.png")
carga_bestias = P("demonic_beasts/loading_screen.png")
pajaro = P("demonic_beasts/hraesvelgr.png")
ciervo = P("deer/Eikthyrnir.png")
perros = P("demonic_beasts/skollandhati.png")
serpiente = P("snake/nidhoggr.png")
rata = P("rat/ratatoskr.png")
surtr = P("surtr/surtr.png")  # "Surtr and the Primordial Flame" en el centro del carrusel (captura propia, 2026-12-03)
ORDEN_BESTIAS = (pajaro, ciervo, perros, serpiente, rata, surtr)  # orden en el carrusel
piso3_superado = P(
    "demonic_beasts/floor_3_cleared_skollandhati_cleaned.png",
    "demonic_beasts/floor_3_cleared_2_skollandhati.png",
    "demonic_beasts/floor_3_cleared_skollandhati_cleaned_2.png",
    nombre="piso3_superado",
)
extra = P("demonic_beasts/extra.png")
fase_1 = P("demonic_beasts/phase_1.png")
fase_2 = P("demonic_beasts/phase_2.png")
fase_3_perros = P("dogs/phase_3_dogs.png")
# Floor 4 del pajaro y del ciervo (imagenes MIT)
fase_3 = P("demonic_beasts/phase_3.png")
fase_4 = P("demonic_beasts/phase_4.png")
piso3_superado_pajaro = P("demonic_beasts/floor_3_cleared_bird.png", "demonic_beasts/floor_3_cleared_2_bird.png",
                          "demonic_beasts/floor_3_cleared_bird_2.png", nombre="piso3_superado_pajaro")
piso3_superado_ciervo = P("demonic_beasts/floor_3_cleared_deer.png", "demonic_beasts/floor_3_cleared_2_deer.png",
                          "demonic_beasts/floor_3_cleared_deer_2.png", nombre="piso3_superado_ciervo")
bloqueo_habilidades = P("demonic_beasts/block_skill_debuff.png")  # el pajaro bloquea habilidades: hay que limpiar
evasion = P("demonic_beasts/evasion.png")  # el pajaro con evasion (fase 4)
inmortalidad = P("demonic_beasts/immortality.png")  # cada icono de inmortalidad del pajaro (fase 3)
buff_rojo = P("deer/red_buff.png", "deer/red_buff_tiny.png", nombre="buff_rojo")  # la ruleta de colores del ciervo
buff_azul = P("deer/blue_buff.png", "deer/blue_buff_tiny.png", nombre="buff_azul")
buff_verde = P("deer/green_buff.png", "deer/green_buff_tiny.png", nombre="buff_verde")
contraataque = P("snake/f3p2_counter.png")  # el ciervo con contraataque (fase 4): ulti de Hel
victoria = P("demonic_beasts/db_victory.png")
criatura_destruida = P("demonic_beasts/creature_destroyed.png")
derrota = P("demonic_beasts/defeat.png")
mision_semanal = P("demonic_beasts/lazy_weekly_mission.png")
recompensa_garantizada = P("demonic_beasts/guaranteed_reward.png")

# ------------------------------------------------------------------- perros
perro_izq_seleccionado = P("dogs/left_target_sel.png", "dogs/p1targetleft.png", nombre="perro_izq_sel")
perro_der_seleccionado = P("dogs/right_target_sel.png", "dogs/right_target_sel2.png", nombre="perro_der_sel")
# Las 6 "nidhoggr": casillas vacias semitransparentes de Nidhoggr (capturas de la prueba de la 0.7.6); con las
# demas daban 0.52-0.65 y el bot no veia su turno.
espacio_vacio = P(*[f"dogs/empty_slot_{i}.png" for i in range(1, 19)],
                  *[f"dogs/empty_slot_nidhoggr_{i}.png" for i in range(1, 7)],
                  # Ratatoskr: los huecos libres brillan en azul (prueba del usuario, 2026-11-09: daban 0,65 y el bot
                  # creia acabado el turno con 2 cartas por jugar)
                  *[f"dogs/empty_slot_ratatoskr_{i}.png" for i in range(1, 3)], nombre="espacio_vacio")

# ------------------------------------------------------------------- cartas
rango_bronce = P("bronze_card.png")
rango_plata = P("silver_card.png")
rango_oro = P("gold_card.png")

# --------------------------------------------------------------- coordenadas
COORD = {
    "centro": (270, 480),
    "talento": (276, 665),
    "deslizar_der": (361, 466),
    "deslizar_izq": (177, 463),
    "mision_semanal": (283, 631),
    "perro_izquierdo": (160, 412),  # perro oscuro
    "perro_derecho": (346, 386),  # perro claro
}

# Cara de cada personaje en la pantalla del equipo (antes de Start), de izquierda a derecha.
# Recorte que evita el nivel, los iconos y el asociado de la esquina. Medido con capturas reales.
RETRATOS = [(x + 22, 290, x + 80, 390) for x in (72, 178, 285, 391)]
HOLGURA_RETRATO = 14

# Cartas de la fila "Skills" en la ficha del heroe (Heroes -> personaje): normal 1, normal 2, ulti.
# (x1, y1, x2, y2). Medido en las fichas de Odin y Freyja: el diseno es el mismo para todos.
FICHA_CARTAS = [(35, 600, 89, 698), (95, 600, 149, 698), (160, 600, 214, 698)]  # margen alrededor del recorte al buscar (por si la pantalla se mueve un poco)

REGION = {
    "espacios_cartas": (150, 690, 410, 800),  # (x1, y1, x2, y2) donde se ven los huecos para cartas
    "mano_4": (61, 822, 517, 945),  # las 8 cartas de la mano con 4 unidades
    # Peleas de demonios (Indura): 7 cartas en la mano y una fila de 6 casillas para jugarlas.
    # Medido en una pelea real de Indura (Chaos) el 2026-10-27.
    "mano_demonio": (50, 812, 520, 938),
    "casillas_demonio": (60, 680, 500, 800),
}

# Casilla vacia de la fila de juego en los demonios (captura propia): cuantas hay = cartas que faltan por
# jugar en este turno (6 al empezarlo, 0 en el turno del demonio).
casilla_vacia_demonio = P("demons/casilla_vacia.png")
