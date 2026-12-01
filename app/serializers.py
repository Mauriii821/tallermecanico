"""Serializadores de la API REST (RF13)."""
from django.utils import timezone
from rest_framework import serializers

from .models import Cliente, OrdenTrabajo, Repuesto, Vehiculo
from .validators import normalizar_patente, normalizar_rut, validar_patente, validar_rut


class ClienteSerializer(serializers.ModelSerializer):
    # Se declara manualmente para normalizar el RUT antes de revisar duplicados
    rut = serializers.CharField(max_length=12)
    cantidad_vehiculos = serializers.SerializerMethodField()

    class Meta:
        model = Cliente
        fields = ["id", "nombre", "rut", "telefono", "email", "direccion", "creado", "cantidad_vehiculos"]
        read_only_fields = ["id", "creado"]

    def get_cantidad_vehiculos(self, obj):
        return obj.vehiculos.count()

    def validate_rut(self, valor):
        rut = normalizar_rut(valor)
        try:
            validar_rut(rut)
        except Exception as error:
            raise serializers.ValidationError(getattr(error, "messages", [str(error)]))
        if Cliente.objects.filter(rut=rut).exists():
            raise serializers.ValidationError("Ya existe un cliente con este RUT.")
        return rut

    def validate_nombre(self, valor):
        nombre = " ".join(valor.split())
        if len(nombre) < 3:
            raise serializers.ValidationError("El nombre debe tener al menos 3 caracteres.")
        return nombre.title()


class VehiculoSerializer(serializers.ModelSerializer):
    patente = serializers.CharField(max_length=8)
    cliente_nombre = serializers.CharField(source="cliente.nombre", read_only=True)

    class Meta:
        model = Vehiculo
        fields = ["id", "patente", "marca", "modelo", "anio", "color", "kilometraje", "cliente", "cliente_nombre"]
        read_only_fields = ["id"]

    def validate_patente(self, valor):
        patente = normalizar_patente(valor)
        try:
            validar_patente(patente)
        except Exception as error:
            raise serializers.ValidationError(getattr(error, "messages", [str(error)]))
        if Vehiculo.objects.filter(patente=patente).exists():
            raise serializers.ValidationError("Ya existe un vehículo con esta patente.")
        return patente

    def validate_anio(self, valor):
        if valor > timezone.now().year + 1:
            raise serializers.ValidationError("El año no puede ser posterior al próximo año.")
        return valor


class RepuestoSerializer(serializers.ModelSerializer):
    stock_bajo = serializers.BooleanField(read_only=True)

    class Meta:
        model = Repuesto
        fields = ["id", "codigo", "nombre", "marca", "precio", "stock", "stock_minimo", "stock_bajo"]
        read_only_fields = ["id"]

    def validate_codigo(self, valor):
        codigo = valor.strip().upper()
        if Repuesto.objects.filter(codigo__iexact=codigo).exists():
            raise serializers.ValidationError("Ya existe un repuesto con este código.")
        return codigo


class OrdenTrabajoSerializer(serializers.ModelSerializer):
    numero = serializers.CharField(read_only=True)
    patente = serializers.CharField(source="vehiculo.patente", read_only=True)
    cliente = serializers.CharField(source="vehiculo.cliente.nombre", read_only=True)
    estado_nombre = serializers.CharField(source="get_estado_display", read_only=True)
    mecanico_nombre = serializers.SerializerMethodField()
    total = serializers.IntegerField(read_only=True)

    class Meta:
        model = OrdenTrabajo
        fields = ["id", "numero", "vehiculo", "patente", "cliente", "mecanico", "mecanico_nombre",
                  "descripcion_problema", "diagnostico", "kilometraje_ingreso", "prioridad", "estado",
                  "estado_nombre", "fecha_ingreso", "fecha_estimada_entrega", "fecha_finalizacion", "total"]
        read_only_fields = fields

    def get_mecanico_nombre(self, obj):
        if not obj.mecanico:
            return None
        return obj.mecanico.get_full_name() or obj.mecanico.username
