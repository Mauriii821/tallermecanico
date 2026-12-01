"""
Carga usuarios de prueba (uno o más por rol) y datos de ejemplo para la demostración.

Uso:
    python manage.py cargar_demo           # crea usuarios y datos si la base está vacía
    python manage.py cargar_demo --reset   # borra los datos del taller y los vuelve a generar
"""
import random
import unicodedata
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from app.models import (
    Cliente,
    DetalleRepuesto,
    DetalleServicio,
    Historial,
    OrdenTrabajo,
    Perfil,
    Repuesto,
    Servicio,
    Vehiculo,
)
from app.roles import ADMINISTRADOR, CLIENTE, MECANICO, RECEPCIONISTA, asignar_rol
from app.validators import calcular_dv

User = get_user_model()
Estado = OrdenTrabajo.Estado

USUARIOS = [
    # usuario, contraseña, nombre, apellido, rol, especialidad
    ("admin", "Admin.2026", "Daniela", "Paredes", ADMINISTRADOR, ""),
    ("recepcion", "Recepcion.2026", "Carolina", "Muñoz", RECEPCIONISTA, ""),
    ("mecanico1", "Mecanico.2026", "Jorge", "Rojas", MECANICO, "Motor y transmisión"),
    ("mecanico2", "Mecanico.2026", "Felipe", "Soto", MECANICO, "Frenos, suspensión y electricidad"),
]

CLIENTES = [
    "Ana María González", "Pedro Fuentes Lagos", "Camila Reyes Bravo", "Luis Alberto Contreras",
    "Valentina Pérez Silva", "Diego Herrera Vidal", "Francisca Morales Tapia", "Cristóbal Navarro Díaz",
    "Javiera Castro Muñoz", "Matías Espinoza Araya", "Constanza Vargas Pino", "Sebastián Torres Leiva",
]

VEHICULOS = [
    ("Toyota", "Yaris"), ("Chevrolet", "Sail"), ("Suzuki", "Swift"), ("Hyundai", "Accent"),
    ("Kia", "Rio"), ("Nissan", "Versa"), ("Mazda", "3"), ("Peugeot", "208"), ("Toyota", "Hilux"),
    ("Mitsubishi", "L200"), ("Chevrolet", "Spark"), ("Hyundai", "Tucson"), ("Kia", "Sportage"),
    ("Suzuki", "Vitara"), ("Nissan", "Navara"),
]
COLORES = ["Blanco", "Gris", "Negro", "Rojo", "Azul", "Plata"]

SERVICIOS = [
    ("Cambio de aceite y filtro", "Aceite sintético y filtro de aceite.", 35000, "1.0"),
    ("Mantención 10.000 km", "Revisión general según pauta del fabricante.", 85000, "2.5"),
    ("Cambio de pastillas de freno", "Pastillas delanteras, revisión de discos.", 45000, "1.5"),
    ("Alineación y balanceo", "Alineación computarizada y balanceo de 4 ruedas.", 30000, "1.0"),
    ("Diagnóstico con escáner", "Lectura de códigos de falla OBD-II.", 25000, "0.5"),
    ("Cambio de correa de distribución", "Incluye tensor y revisión de bomba de agua.", 180000, "4.0"),
    ("Revisión sistema eléctrico", "Batería, alternador y motor de arranque.", 40000, "1.5"),
    ("Cambio de amortiguadores", "Par delantero o trasero.", 90000, "3.0"),
]

REPUESTOS = [
    ("FIL-ACE-01", "Filtro de aceite", "Bosch", 6500, 40, 8),
    ("ACE-5W30-4L", "Aceite sintético 5W30 4L", "Castrol", 38000, 25, 6),
    ("PAS-FRE-DEL", "Pastillas de freno delanteras", "Brembo", 32000, 18, 4),
    ("DIS-FRE-DEL", "Disco de freno delantero", "Brembo", 45000, 10, 3),
    ("FIL-AIR-01", "Filtro de aire", "Mann", 9500, 30, 6),
    ("BUJ-NGK-01", "Bujía iridio", "NGK", 8900, 48, 12),
    ("BAT-12V-60", "Batería 12V 60Ah", "Bosch", 89000, 6, 2),
    ("COR-DIS-01", "Kit correa de distribución", "Gates", 120000, 5, 2),
    ("AMO-DEL-01", "Amortiguador delantero", "Monroe", 55000, 8, 2),
    ("LIQ-FRE-01", "Líquido de frenos DOT4 1L", "Bosch", 7500, 20, 5),
    ("REF-VER-4L", "Refrigerante 4L", "Prestone", 14000, 3, 4),
    ("FIL-COM-01", "Filtro de combustible", "Mann", 12500, 2, 3),
]

PROBLEMAS = [
    "Ruido al frenar en la parte delantera.", "Corresponde mantención por kilometraje.",
    "Se enciende luz de check engine.", "El vehículo tira hacia la derecha.",
    "Cuesta dar arranque en las mañanas.", "Vibración en el volante sobre 90 km/h.",
    "Pérdida de potencia en subidas.", "Golpeteo en la suspensión al pasar lomos de toro.",
]
DIAGNOSTICOS = [
    "Pastillas gastadas bajo el mínimo; discos en buen estado.",
    "Pauta de mantención aplicada, sin observaciones adicionales.",
    "Sensor de oxígeno con lectura irregular; se limpia y se borran códigos.",
    "Alineación fuera de rango; neumáticos con desgaste parejo.",
    "Batería con baja capacidad de arranque; se reemplaza.",
    "Ruedas desbalanceadas; se corrige balanceo.",
    "Filtro de aire y bujías en mal estado; se reemplazan.",
    "Amortiguadores delanteros con fuga de aceite; se reemplazan.",
]


class Command(BaseCommand):
    help = "Crea usuarios de prueba para cada rol y datos de demostración del taller."

    def add_arguments(self, parser):
        parser.add_argument("--reset", action="store_true", help="Borra los datos del taller antes de cargar.")

    @transaction.atomic
    def handle(self, *args, **options):
        random.seed(2026)
        call_command("crear_roles")
        self._crear_usuarios()

        if options["reset"]:
            Historial.objects.all().delete()
            DetalleServicio.objects.all().delete()
            DetalleRepuesto.objects.all().delete()
            OrdenTrabajo.objects.all().delete()
            Vehiculo.objects.all().delete()
            Cliente.objects.all().delete()
            Servicio.objects.all().delete()
            Repuesto.objects.all().delete()
            self.stdout.write("Datos anteriores eliminados.")
        elif Cliente.objects.exists():
            self.stdout.write(self.style.WARNING(
                "Ya existen datos del taller; no se cargaron datos de ejemplo. Use --reset para regenerarlos."))
            self._crear_usuario_cliente()
            return

        servicios = [Servicio.objects.create(nombre=n, descripcion=d, precio=p, duracion_horas=h)
                     for n, d, p, h in SERVICIOS]
        repuestos = [Repuesto.objects.create(codigo=c, nombre=n, marca=m, precio=p, stock=s, stock_minimo=sm)
                     for c, n, m, p, s, sm in REPUESTOS]
        clientes = self._crear_clientes()
        vehiculos = self._crear_vehiculos(clientes)
        self._crear_ordenes(vehiculos, servicios, repuestos)
        self._crear_usuario_cliente()

        self.stdout.write(self.style.SUCCESS(
            f"Datos de ejemplo cargados: {Cliente.objects.count()} clientes, {Vehiculo.objects.count()} vehículos, "
            f"{OrdenTrabajo.objects.count()} órdenes, {Historial.objects.count()} registros de historial."
        ))

    # ------------------------------------------------------------------
    def _crear_usuarios(self):
        for username, clave, nombre, apellido, rol, especialidad in USUARIOS:
            usuario, creado = User.objects.get_or_create(
                username=username,
                defaults={"first_name": nombre, "last_name": apellido, "email": f"{username}@taller.local"},
            )
            if creado:
                usuario.set_password(clave)
            if rol == ADMINISTRADOR:
                usuario.is_staff = True
                usuario.is_superuser = True
            usuario.save()
            asignar_rol(usuario, rol)
            perfil, _ = Perfil.objects.get_or_create(usuario=usuario)
            perfil.especialidad = especialidad
            perfil.telefono = perfil.telefono or f"+5697{random.randint(1000000, 9999999)}"
            perfil.save()
            estado = "creado" if creado else "ya existía"
            self.stdout.write(f"  Usuario {username} ({rol}) {estado}")
        self.usuarios = {u: User.objects.get(username=u) for u, *_ in USUARIOS}

    def _crear_usuario_cliente(self):
        """Usuario de prueba 'cliente' ligado a un cliente que tenga órdenes."""
        usuario = User.objects.filter(username="cliente").first()
        if usuario and Cliente.objects.filter(usuario=usuario).exists():
            self.stdout.write("  Usuario cliente ya existía")
            return
        ficha = (Cliente.objects.filter(usuario__isnull=True, vehiculos__ordenes__isnull=False)
                 .distinct().order_by("nombre").first())
        if ficha is None:
            return
        if usuario is None:
            partes = ficha.nombre.split()
            usuario = User.objects.create_user(
                username="cliente", password="Cliente.2026", email=ficha.email,
                first_name=partes[0], last_name=" ".join(partes[1:]),
            )
        asignar_rol(usuario, CLIENTE)
        ficha.usuario = usuario
        ficha.save(update_fields=["usuario"])
        self.stdout.write(f"  Usuario cliente (Cliente) ligado a {ficha.nombre}, RUT {ficha.rut}")

    def _crear_clientes(self):
        clientes = []
        usados = set()
        for nombre in CLIENTES:
            numero = random.randint(8_000_000, 22_000_000)
            while numero in usados:
                numero += 1
            usados.add(numero)
            primer_nombre = unicodedata.normalize("NFKD", nombre.split()[0]).encode("ascii", "ignore").decode()
            correo = f"{primer_nombre.lower()}{random.randint(1, 99)}@correo.cl"
            clientes.append(Cliente.objects.create(
                nombre=nombre,
                rut=f"{numero}-{calcular_dv(numero)}",
                telefono=f"+569{random.randint(10000000, 99999999)}",
                email=correo if random.random() < 0.8 else "",
                direccion=f"Calle {random.choice(['Merced', 'Yungay', 'Prat', 'Carmen', 'Estado'])} "
                          f"{random.randint(100, 2500)}, Curicó",
            ))
        return clientes

    def _crear_vehiculos(self, clientes):
        consonantes = "BCDFGHJKLPRSTVWXYZ"
        vehiculos = []
        patentes = set()
        for i, (marca, modelo) in enumerate(VEHICULOS):
            patente = ""
            while not patente or patente in patentes:
                patente = "".join(random.choice(consonantes) for _ in range(4)) + f"{random.randint(10, 99)}"
            patentes.add(patente)
            vehiculos.append(Vehiculo.objects.create(
                cliente=clientes[i % len(clientes)],
                patente=patente,
                marca=marca,
                modelo=modelo,
                anio=random.randint(2012, 2025),
                color=random.choice(COLORES),
                kilometraje=random.randint(15_000, 120_000),
            ))
        return vehiculos

    def _historial(self, usuario, accion, descripcion, orden, fecha):
        Historial.objects.create(usuario=usuario, accion=accion, entidad="Orden de trabajo",
                                 objeto_id=orden.pk, descripcion=descripcion, fecha=fecha)

    def _crear_ordenes(self, vehiculos, servicios, repuestos):
        ahora = timezone.now()
        recepcion = self.usuarios["recepcion"]
        mecanicos = [self.usuarios["mecanico1"], self.usuarios["mecanico2"]]

        # Fechas de ingreso repartidas en los últimos ~6 meses, de la más antigua a la más reciente
        fechas = sorted(ahora - timedelta(days=random.randint(0, 170), hours=random.randint(0, 9))
                        for _ in range(38))
        activos = set()
        for fecha in fechas:
            dias_atras = (ahora - fecha).days
            disponibles = [v for v in vehiculos if v.pk not in activos]
            if not disponibles:
                break
            vehiculo = random.choice(disponibles)

            if dias_atras > 10:
                estado = random.choices([Estado.ENTREGADA, Estado.FINALIZADA, Estado.CANCELADA], [75, 10, 15])[0]
            elif dias_atras > 3:
                estado = random.choice([Estado.EN_PROCESO, Estado.FINALIZADA, Estado.ENTREGADA])
            else:
                estado = random.choice([Estado.PENDIENTE, Estado.EN_PROCESO, Estado.PENDIENTE])
            if estado in (Estado.PENDIENTE, Estado.EN_PROCESO):
                activos.add(vehiculo.pk)

            vehiculo.kilometraje += random.randint(800, 6000)
            vehiculo.save(update_fields=["kilometraje"])
            indice = random.randrange(len(PROBLEMAS))
            mecanico = random.choice(mecanicos)
            if estado == Estado.PENDIENTE and random.random() < 0.4:
                mecanico = None

            orden = OrdenTrabajo.objects.create(
                vehiculo=vehiculo,
                mecanico=mecanico,
                creada_por=recepcion,
                descripcion_problema=PROBLEMAS[indice],
                diagnostico="" if estado == Estado.PENDIENTE else DIAGNOSTICOS[indice],
                kilometraje_ingreso=vehiculo.kilometraje,
                prioridad=random.choices(["BAJA", "MEDIA", "ALTA"], [3, 5, 2])[0],
                estado=estado,
                fecha_ingreso=fecha,
                fecha_estimada_entrega=(fecha + timedelta(days=random.randint(1, 4))).date(),
            )
            self._historial(recepcion, "CREAR", f"Creó la orden {orden.numero} para {vehiculo.patente}", orden, fecha)

            if estado != Estado.PENDIENTE:
                inicio = min(fecha + timedelta(hours=random.randint(1, 20)), ahora)
                self._historial(mecanico, "ESTADO", f"{orden.numero}: Pendiente → En proceso", orden, inicio)
                for servicio in random.sample(servicios, random.randint(1, 2)):
                    DetalleServicio.objects.create(orden=orden, servicio=servicio, precio=servicio.precio)
                for repuesto in random.sample(repuestos, random.randint(0, 2)):
                    cantidad = random.randint(1, 2)
                    if estado == Estado.CANCELADA or repuesto.stock - cantidad < 1:
                        continue
                    repuesto.stock -= cantidad
                    repuesto.save(update_fields=["stock"])
                    DetalleRepuesto.objects.create(orden=orden, repuesto=repuesto, cantidad=cantidad,
                                                   precio_unitario=repuesto.precio)

                if estado in (Estado.FINALIZADA, Estado.ENTREGADA):
                    fin = min(inicio + timedelta(days=random.randint(1, 3)), ahora)
                    orden.fecha_finalizacion = fin
                    self._historial(mecanico, "ESTADO", f"{orden.numero}: En proceso → Finalizada", orden, fin)
                    if estado == Estado.ENTREGADA:
                        entrega = min(fin + timedelta(days=1), ahora)
                        orden.fecha_entrega = entrega
                        self._historial(recepcion, "ESTADO", f"{orden.numero}: Finalizada → Entregada", orden, entrega)
                    orden.save(update_fields=["fecha_finalizacion", "fecha_entrega"])
                elif estado == Estado.CANCELADA:
                    self._historial(recepcion, "ESTADO", f"{orden.numero}: En proceso → Cancelada", orden,
                                    min(inicio + timedelta(days=1), ahora))
