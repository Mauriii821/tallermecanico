from django.urls import path

from . import api, views

urlpatterns = [
    # Inicio y cierre de sesión, perfil y usuarios
    path("login/", views.IniciarSesionView.as_view(), name="login"),
    path("logout/", views.CerrarSesionView.as_view(), name="logout"),
    path("perfil/", views.perfil, name="perfil"),
    path("perfil/editar/", views.editar_perfil, name="editar_perfil"),
    path("perfil/password/", views.CambiarPasswordView.as_view(), name="cambiar_password"),
    path("usuarios/", views.lista_usuarios, name="usuarios"),
    path("usuarios/nuevo/", views.crear_usuario, name="crear_usuario"),
    path("usuarios/<int:pk>/editar/", views.editar_usuario, name="editar_usuario"),

    # Panel principal
    path("", views.inicio, name="inicio"),

    # Clientes
    path("clientes/", views.ClienteLista.as_view(), name="clientes"),
    path("clientes/nuevo/", views.ClienteCrear.as_view(), name="cliente_crear"),
    path("clientes/<int:pk>/", views.ClienteDetalle.as_view(), name="cliente_detalle"),
    path("clientes/<int:pk>/editar/", views.ClienteEditar.as_view(), name="cliente_editar"),
    path("clientes/<int:pk>/eliminar/", views.ClienteEliminar.as_view(), name="cliente_eliminar"),

    # Vehículos
    path("vehiculos/", views.VehiculoLista.as_view(), name="vehiculos"),
    path("vehiculos/nuevo/", views.VehiculoCrear.as_view(), name="vehiculo_crear"),
    path("vehiculos/<int:pk>/", views.VehiculoDetalle.as_view(), name="vehiculo_detalle"),
    path("vehiculos/<int:pk>/editar/", views.VehiculoEditar.as_view(), name="vehiculo_editar"),
    path("vehiculos/<int:pk>/eliminar/", views.VehiculoEliminar.as_view(), name="vehiculo_eliminar"),

    # Servicios
    path("servicios/", views.ServicioLista.as_view(), name="servicios"),
    path("servicios/nuevo/", views.ServicioCrear.as_view(), name="servicio_crear"),
    path("servicios/<int:pk>/editar/", views.ServicioEditar.as_view(), name="servicio_editar"),
    path("servicios/<int:pk>/eliminar/", views.ServicioEliminar.as_view(), name="servicio_eliminar"),

    # Repuestos
    path("repuestos/", views.RepuestoLista.as_view(), name="repuestos"),
    path("repuestos/nuevo/", views.RepuestoCrear.as_view(), name="repuesto_crear"),
    path("repuestos/<int:pk>/editar/", views.RepuestoEditar.as_view(), name="repuesto_editar"),
    path("repuestos/<int:pk>/eliminar/", views.RepuestoEliminar.as_view(), name="repuesto_eliminar"),

    # Órdenes de trabajo
    path("ordenes/", views.lista_ordenes, name="ordenes"),
    path("ordenes/nueva/", views.crear_orden, name="orden_crear"),
    path("ordenes/<int:pk>/", views.detalle_orden, name="orden_detalle"),
    path("ordenes/<int:pk>/editar/", views.editar_orden, name="orden_editar"),
    path("ordenes/<int:pk>/eliminar/", views.eliminar_orden, name="orden_eliminar"),
    path("ordenes/<int:pk>/estado/", views.cambiar_estado, name="orden_estado"),
    path("ordenes/<int:pk>/diagnostico/", views.guardar_diagnostico, name="orden_diagnostico"),
    path("ordenes/<int:pk>/servicios/agregar/", views.agregar_servicio, name="orden_agregar_servicio"),
    path("ordenes/<int:pk>/servicios/<int:detalle_pk>/quitar/", views.quitar_servicio,
         name="orden_quitar_servicio"),
    path("ordenes/<int:pk>/repuestos/agregar/", views.agregar_repuesto, name="orden_agregar_repuesto"),
    path("ordenes/<int:pk>/repuestos/<int:detalle_pk>/quitar/", views.quitar_repuesto,
         name="orden_quitar_repuesto"),
    path("ordenes/<int:pk>/comprobante.pdf", views.comprobante_pdf, name="orden_comprobante"),

    # Portal del cliente
    path("mis-ordenes/", views.mis_ordenes, name="mis_ordenes"),
    path("mis-ordenes/<int:pk>/", views.mi_orden, name="mi_orden"),
    path("clientes/<int:pk>/acceso/", views.acceso_cliente, name="acceso_cliente"),
    path("clientes/<int:pk>/acceso/desactivar/", views.desactivar_acceso_cliente, name="desactivar_acceso_cliente"),

    # Seguimiento público con código QR (sin iniciar sesión)
    path("seguimiento/<str:token>/", views.seguimiento, name="seguimiento"),

    # Reportes e historial
    path("reportes/", views.reporte_ordenes, name="reportes"),
    path("historial/", views.historial, name="historial"),

    # API REST (Django REST Framework)
    path("api/", api.indice_api, name="api_indice"),
    path("api/clientes/", api.ApiClientes.as_view(), name="api_clientes"),
    path("api/clientes/<int:pk>/", api.ApiClienteDetalle.as_view(), name="api_cliente_detalle"),
    path("api/vehiculos/", api.ApiVehiculos.as_view(), name="api_vehiculos"),
    path("api/vehiculos/<int:pk>/", api.ApiVehiculoDetalle.as_view(), name="api_vehiculo_detalle"),
    path("api/repuestos/", api.ApiRepuestos.as_view(), name="api_repuestos"),
    path("api/ordenes/", api.ApiOrdenes.as_view(), name="api_ordenes"),
    path("api/ordenes/<int:pk>/", api.ApiOrdenDetalle.as_view(), name="api_orden_detalle"),
]
