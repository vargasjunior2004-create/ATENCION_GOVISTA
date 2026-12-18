import unicodedata
import uuid

from django.db import models
from django.utils import timezone
from django.contrib.auth.hashers import make_password, check_password
from .domain import SOLICITUD_STATUS_CHOICES



def normalize_user_name(value):
    """Normaliza el nombre de acceso sin perder la grafía visible.

    Se usa para que ``Juan`` y ``juan`` no puedan coexistir y para que el
    login sea inequívoco. No se eliminan acentos: ``José`` y ``Jose``
    pueden ser personas distintas.
    """
    value = unicodedata.normalize('NFKC', value or '')
    return ' '.join(value.split()).casefold()[:120]


class User(models.Model):
    """Usuario del sistema. Modelo mock: la contraseña se guarda hasheada
    con el hasher estándar de Django."""
    ROLE_CHOICES = [('admin', 'admin'), ('ventas', 'ventas')]

    name = models.CharField(max_length=120)
    name_normalized = models.CharField(
        max_length=120, unique=True, null=True, blank=True, editable=False,
        help_text='Nombre normalizado para login y unicidad.')
    password = models.CharField(max_length=255)
    role = models.CharField(max_length=10, choices=ROLE_CHOICES, default='ventas')
    active = models.BooleanField(default=True)
    last_login_at = models.DateTimeField(null=True, blank=True)
    last_login_ip = models.GenericIPAddressField(null=True, blank=True)
    password_changed_at = models.DateTimeField(null=True, blank=True)
    must_change_password = models.BooleanField(default=False)
    token_version = models.PositiveIntegerField(default=0)
    failed_login_count = models.PositiveIntegerField(default=0)
    locked_until = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, null=True)
    updated_at = models.DateTimeField(auto_now=True, null=True)

    def save(self, *args, **kwargs):
        normalized = normalize_user_name(self.name)
        if normalized:
            self.name_normalized = normalized
        super().save(*args, **kwargs)

    def set_password(self, raw, changed_at=None):
        self.password = make_password(raw)
        self.password_changed_at = changed_at or timezone.now()
        self.token_version += 1
        self.must_change_password = False

    def check_password(self, raw):
        return check_password(raw, self.password)

    def bump_token_version(self):
        self.token_version += 1

    @property
    def is_authenticated(self):
        return self.active

    @property
    def is_anonymous(self):
        return False

    def __str__(self):
        return f'{self.name} ({self.role})'


class UserSession(models.Model):
    """Sesión JWT individual revocable en el servidor."""
    user = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name='sessions')
    session_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    revoked_at = models.DateTimeField(null=True, blank=True)
    revoked_reason = models.CharField(max_length=40, blank=True, default='')

    class Meta:
        ordering = ['-created_at', '-id']
        indexes = [
            models.Index(fields=['user', 'revoked_at']),
            models.Index(fields=['expires_at']),
        ]

    @property
    def is_active(self):
        return self.revoked_at is None and self.expires_at > timezone.now()


class Role(models.Model):
    """Rol permanente administrable del sistema.

    ``is_system_role`` significa "protegido": no se renombra, desactiva ni
    elimina desde la interfaz. ``grants_full_access`` es distinto: solo el
    rol de Administrador de sistemas lo tiene. Gerente puede ser protegido
    sin convertirse en superadministrador.
    """
    code = models.SlugField(max_length=40, unique=True)
    name = models.CharField(max_length=120)
    description = models.CharField(max_length=255, blank=True, default='')
    active = models.BooleanField(default=True)
    is_system_role = models.BooleanField(default=False)
    grants_full_access = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['name', 'id']


class Permission(models.Model):
    """Permiso granular expresado como módulo + recurso + acción.

    Los permisos antiguos de dos niveles (``module.action``) siguen siendo
    válidos: ``resource`` queda vacío. Los nuevos usan
    ``module.resource.action``.
    """
    ACTION_CHOICES = [
        ('view', 'Consultar'),
        ('create', 'Crear'),
        ('change', 'Modificar'),
        ('delete', 'Eliminar'),
        ('manage', 'Administrar'),
        ('export', 'Exportar'),
        ('assign', 'Asignar'),
        ('approve', 'Aprobar'),
        ('reject', 'Rechazar'),
        ('cancel', 'Cancelar'),
        ('close', 'Cerrar'),
        ('reopen', 'Reabrir'),
        ('change_status', 'Cambiar estado'),
        ('download', 'Descargar'),
        ('restore', 'Restaurar'),
        ('verify', 'Verificar'),
        ('schedule', 'Programar'),
        ('reset_password', 'Restablecer contraseña'),
        ('revoke', 'Revocar'),
        ('unlock', 'Desbloquear'),
        ('configure', 'Configurar'),
        ('execute', 'Ejecutar'),
    ]

    module = models.SlugField(max_length=60)
    resource = models.SlugField(max_length=60, blank=True, default='')
    action = models.CharField(max_length=24, choices=ACTION_CHOICES)
    name = models.CharField(max_length=120)
    description = models.CharField(max_length=255, blank=True, default='')
    active = models.BooleanField(default=True)
    is_reserved = models.BooleanField(
        default=False,
        help_text='Solo el administrador de sistemas puede ejercerlo o asignarlo.')
    sort_order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ['module', 'resource', 'action']
        constraints = [
            models.UniqueConstraint(
                fields=['module', 'resource', 'action'],
                name='unique_permission_module_resource_action')
        ]

    @property
    def code(self):
        if self.resource:
            return f'{self.module}.{self.resource}.{self.action}'
        return f'{self.module}.{self.action}'


class RolePermission(models.Model):
    role = models.ForeignKey(Role, on_delete=models.CASCADE, related_name='role_permissions')
    permission = models.ForeignKey(Permission, on_delete=models.CASCADE, related_name='role_permissions')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['role', 'permission'], name='unique_role_permission')
        ]


class UserRole(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='role_assignments')
    role = models.ForeignKey(Role, on_delete=models.PROTECT, related_name='user_assignments')
    assigned_by = models.ForeignKey(
        User, null=True, blank=True, on_delete=models.SET_NULL,
        related_name='roles_assigned')
    assigned_at = models.DateTimeField(auto_now_add=True)
    revoked_at = models.DateTimeField(null=True, blank=True)
    active = models.BooleanField(default=True)

    class Meta:
        indexes = [models.Index(fields=['user', 'active'])]


class TemporaryFunction(models.Model):
    """Catálogo de funciones temporales, no cargos permanentes."""
    code = models.SlugField(max_length=40, unique=True)
    name = models.CharField(max_length=120)
    description = models.CharField(max_length=255, blank=True, default='')
    active = models.BooleanField(default=True)


class TemporaryAssignment(models.Model):
    STATUS_CHOICES = [
        ('scheduled', 'Programada'),
        ('active', 'Activa'),
        ('finished', 'Finalizada'),
        ('revoked', 'Revocada'),
    ]

    user = models.ForeignKey(User, on_delete=models.PROTECT, related_name='temporary_assignments')
    function = models.ForeignKey(
        TemporaryFunction, on_delete=models.PROTECT, related_name='assignments')
    assigned_by = models.ForeignKey(
        User, on_delete=models.PROTECT, related_name='temporary_assignments_created')
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField()
    finished_at = models.DateTimeField(null=True, blank=True)
    status = models.CharField(max_length=12, choices=STATUS_CHOICES, default='scheduled')
    notes = models.CharField(max_length=500, blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-starts_at', '-id']
        indexes = [
            models.Index(fields=['user', 'function', 'status']),
            models.Index(fields=['starts_at', 'ends_at']),
        ]


class Plan(models.Model):
    """Plan de servicio. total = monthly + installation (regla de negocio)."""
    TYPE_CHOICES = [('internet', 'internet'), ('tv', 'tv'), ('combo', 'combo')]

    code = models.CharField(max_length=30, unique=True)
    label = models.CharField(max_length=120)
    type = models.CharField(max_length=10, choices=TYPE_CHOICES)
    speed = models.PositiveIntegerField(null=True, blank=True)
    monthly = models.DecimalField(max_digits=12, decimal_places=2)
    installation = models.DecimalField(max_digits=12, decimal_places=2)
    active = models.BooleanField(default=True)
    legacy = models.BooleanField(
        default=False,
        help_text='Plan del catalogo anterior; solo se ofrece en retiros.')

    @property
    def total(self):
        return self.monthly + self.installation

    def __str__(self):
        return f'{self.code} - {self.label}'


class TipoSolicitud(models.Model):
    """Catalogo de tipos de solicitud, administrable desde el panel.

    `code` es solo la llave que se guarda en Sale.requestType. `modo` es
    lo que decide las reglas de cobro, y por eso estan separados: rename
    de un tipo no debe romper el historial de movimientos.

    Todo tipo nuevo nace en SIMPLE, o sea sin reglas especiales, y hay
    que cambiarlo a mano. Eso es deliberado: un tipo nuevo que nadie
    reviso nunca debe cobrar una instalacion que la operacion no espera.
    """

    class Modo(models.TextChoices):
        """Reglas de negocio que dispara el tipo de solicitud."""
        NUEVO = 'nuevo', 'Nuevo contrato'
        RETIRO = 'retiro', 'Retiro'
        BAJA_TEMPORAL = 'baja_temporal', 'Baja temporal'
        CAMBIO_PLAN = 'cambio_plan', 'Cambio de plan'
        ADICION = 'adicion', 'Adicion'
        TRASLADO = 'traslado', 'Traslado externo'
        SIMPLE = 'simple', 'Sin reglas especiales'

    code = models.SlugField(max_length=20, unique=True)
    nombre = models.CharField(max_length=120)
    descripcion = models.CharField(max_length=255, blank=True, default='')
    modo = models.CharField(max_length=20, choices=Modo, default=Modo.SIMPLE)
    activo = models.BooleanField(default=True)
    orden = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['orden', 'nombre']

    def __str__(self):
        return self.nombre


class Motivo(models.Model):
    """Catalogo administrable de motivos de movimiento.

    Reemplaza a las listas fijas que vivian en el formulario. Cada motivo
    pertenece a UNA categoria y esa categoria decide en que formulario se
    ofrece: 'cambio' solo en cambios de plan, 'retiro' solo en retiros.

    Igual que TipoSolicitud, un motivo NUNCA se borra fisicamente si tiene
    movimientos: se desactiva. Asi el historial conserva su trazabilidad.
    """

    CATEGORIA_CHOICES = [
        ('cambio', 'Motivo del cambio'),
        ('retiro', 'Motivo del retiro'),
    ]

    categoria = models.CharField(max_length=10, choices=CATEGORIA_CHOICES)
    nombre = models.CharField(max_length=120)
    descripcion = models.CharField(max_length=255, blank=True, default='')
    activo = models.BooleanField(default=True)
    orden = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['categoria', 'orden', 'nombre']

    def __str__(self):
        return f'{self.get_categoria_display()}: {self.nombre}'


class Promotion(models.Model):
    """Promocion asociada a un plan. Permite ofrecer precios especiales
    durante un periodo de vigencia sin crear planes duplicados."""
    name = models.CharField(max_length=120)
    plan = models.ForeignKey(Plan, on_delete=models.CASCADE, related_name='promotions')

    apply_installation = models.BooleanField(
        default=False, help_text='Si aplica precio promocional a instalacion')
    apply_monthly = models.BooleanField(
        default=False, help_text='Si aplica precio promocional a mensualidad')

    installation_price = models.DecimalField(
        max_digits=12, decimal_places=2, null=True, blank=True,
        help_text='Precio promocional de instalacion (solo si apply_installation)')
    monthly_price = models.DecimalField(
        max_digits=12, decimal_places=2, null=True, blank=True,
        help_text='Precio promocional de mensualidad (solo si apply_monthly)')

    start_date = models.DateField()
    end_date = models.DateField()
    active = models.BooleanField(default=True)

    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.ForeignKey(
        User, null=True, blank=True, on_delete=models.SET_NULL,
        related_name='promotions_created')

    class Meta:
        ordering = ['-start_date', '-id']

    def __str__(self):
        return f'{self.name} ({self.plan.code})'

    @property
    def is_current(self):
        from django.utils import timezone as tz
        today = tz.localdate()
        return self.active and self.start_date <= today <= self.end_date


class TarifaTraslado(models.Model):
    """Catalogo de tarifas comerciales para traslados externos."""
    SERVICE_CHOICES = [
        ('combo', 'Combo'),
        ('internet', 'Internet individual'),
        ('tv', 'TV cable individual'),
    ]

    service_type = models.CharField(max_length=20, choices=SERVICE_CHOICES,
                                    unique=True)
    name = models.CharField(max_length=120)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    created_by = models.ForeignKey(
        User, null=True, blank=True, on_delete=models.SET_NULL,
        related_name='transfer_tariffs_created')
    updated_by = models.ForeignKey(
        User, null=True, blank=True, on_delete=models.SET_NULL,
        related_name='transfer_tariffs_updated')

    class Meta:
        ordering = ['name']

    def __str__(self):
        return f'{self.name} - {self.amount:.2f} Bs'


class TarifaTrasladoHistorial(models.Model):
    """Historial append-only de cambios del catalogo de tarifas."""
    tarifa = models.ForeignKey(
        TarifaTraslado, on_delete=models.PROTECT, related_name='history')
    previous_amount = models.DecimalField(max_digits=12, decimal_places=2)
    new_amount = models.DecimalField(max_digits=12, decimal_places=2)
    previous_active = models.BooleanField()
    new_active = models.BooleanField()
    action = models.CharField(max_length=30)
    changed_by = models.ForeignKey(
        User, null=True, blank=True, on_delete=models.SET_NULL,
        related_name='transfer_tariff_changes')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at', '-id']


def normalize_coverage_zone_name(value):
    normalized = unicodedata.normalize('NFKC', value or '')
    return ' '.join(normalized.split())


def normalize_canal_captacion_name(value):
    return normalize_coverage_zone_name(value)


class CoverageZone(models.Model):
    name = models.CharField(max_length=120)
    normalized_name = models.CharField(max_length=120, unique=True, editable=False)
    description = models.TextField(blank=True, default='')
    google_maps_url = models.URLField(max_length=500, blank=True, default='')
    is_active = models.BooleanField(default=True)
    created_by = models.ForeignKey(
        User, null=True, blank=True, on_delete=models.PROTECT,
        related_name='coverage_zones_created')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'coverage_zones'
        ordering = ['name', 'id']

    def save(self, *args, **kwargs):
        self.name = normalize_coverage_zone_name(self.name)
        self.normalized_name = self.name.casefold()
        super().save(*args, **kwargs)

    def __str__(self):
        return self.name


class CanalCaptacion(models.Model):
    """Catalogo administrable de canales de captacion.

    Responde a la pregunta comercial "¿Como nos conocio?". Se administra
    desde Gestion Comercial y solo se desactiva: las solicitudes historicas
    conservan su relacion mediante la FK de Sale.
    """

    nombre = models.CharField(max_length=120)
    nombre_normalizado = models.CharField(
        max_length=120, unique=True, editable=False)
    descripcion = models.CharField(max_length=255, blank=True, default='')
    activo = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['nombre', 'id']

    def save(self, *args, **kwargs):
        self.nombre = normalize_canal_captacion_name(self.nombre)
        self.nombre_normalizado = self.nombre.casefold()
        super().save(*args, **kwargs)

    def __str__(self):
        return self.nombre


class Customer(models.Model):
    """Cliente maestro (KARDEX). Clave natural: code."""
    STATUS_CHOICES = [
        ('activo', 'Activo'),
        ('inactivo', 'Inactivo'),
        ('observado', 'Observado'),
    ]

    code = models.CharField(max_length=40, unique=True)
    name = models.CharField(max_length=160)
    ci = models.CharField(
        max_length=30, blank=True, default='', db_index=True,
        help_text='Carnet de identidad; puede faltar en registros históricos')
    phone = models.CharField(max_length=40, blank=True, default='')
    status = models.CharField(
        max_length=12, choices=STATUS_CHOICES, default='activo')
    active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f'{self.code} {self.name}'


class CustomerService(models.Model):
    """Servicio reportado por un sistema externo, sin convertirlo en contrato."""
    SOURCE_SOFTV = 'softv'
    SOURCE_CHOICES = [(SOURCE_SOFTV, 'SOFTV')]

    HOMOLOGATION_PENDING = 'pending'
    HOMOLOGATION_VERIFIED = 'verified'
    HOMOLOGATION_UNMATCHED = 'unmatched'
    HOMOLOGATION_CHOICES = [
        (HOMOLOGATION_PENDING, 'Pendiente'),
        (HOMOLOGATION_VERIFIED, 'Verificado'),
        (HOMOLOGATION_UNMATCHED, 'Sin equivalencia'),
    ]

    customer = models.ForeignKey(
        Customer, on_delete=models.PROTECT, related_name='external_services')
    source = models.CharField(
        max_length=20, choices=SOURCE_CHOICES, default=SOURCE_SOFTV)
    source_customer_code = models.CharField(max_length=40, db_index=True)
    raw_name = models.CharField(max_length=255)
    raw_name_normalized = models.CharField(max_length=255)
    plan = models.ForeignKey(
        Plan, null=True, blank=True, on_delete=models.PROTECT,
        related_name='external_customer_services')
    homologation_status = models.CharField(
        max_length=20, choices=HOMOLOGATION_CHOICES,
        default=HOMOLOGATION_PENDING)
    # SOFTV no proporciona este dato actualmente. NULL significa
    # "desconocido", no un estado operativo inventado.
    service_status = models.CharField(max_length=40, null=True, blank=True)
    source_period = models.CharField(max_length=40, blank=True, default='')
    source_year = models.PositiveIntegerField(null=True, blank=True)
    source_file = models.CharField(max_length=255, blank=True, default='')
    source_row = models.PositiveIntegerField(null=True, blank=True)
    first_seen_at = models.DateTimeField(auto_now_add=True)
    last_seen_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['source', 'customer', 'raw_name_normalized'],
                name='unique_external_service_per_customer',
            ),
        ]
        indexes = [
            models.Index(fields=['customer', 'source']),
            models.Index(fields=['source', 'homologation_status']),
        ]

    def __str__(self):
        return f'{self.source_customer_code} {self.raw_name}'


class Contract(models.Model):
    """Contrato histórico de una contratación o recontratación.

    Sale conserva el movimiento comercial; este modelo conserva la relación
    estable entre cliente, servicio y medidor de luz.
    """
    STATUS_CHOICES = [
        ('activo', 'Activo'),
        ('retirado', 'Retirado'),
        ('suspendido', 'Suspendido'),
        ('inactivo', 'Inactivo'),
    ]
    ORIGIN_CHOICES = [
        ('oficina', 'OFICINA'),
        ('virtual', 'VIRTUAL'),
        ('externo', 'EXTERNO'),
    ]
    METER_REVIEW_CHOICES = [
        ('pendiente', 'Pendiente'),
        ('verificado', 'Verificado'),
        ('observado', 'Observado'),
    ]

    number = models.CharField(max_length=40, unique=True)
    customer = models.ForeignKey(
        Customer, on_delete=models.PROTECT, related_name='contracts')
    sale = models.OneToOneField(
        'Sale', null=True, blank=True, on_delete=models.PROTECT,
        related_name='contract')
    service_type = models.CharField(max_length=20)
    plan = models.ForeignKey(Plan, on_delete=models.PROTECT, related_name='contracts')
    plan_name = models.CharField(max_length=120, blank=True, default='')
    contracted_on = models.DateField()
    status = models.CharField(
        max_length=12, choices=STATUS_CHOICES, null=True, blank=True,
        default=None)
    origin = models.CharField(
        max_length=10, choices=ORIGIN_CHOICES, null=True, blank=True,
        default=None)
    external_seller = models.CharField(max_length=160, blank=True, default='')
    seller_user = models.ForeignKey(
        User, null=True, blank=True, on_delete=models.SET_NULL,
        related_name='contracts_as_seller')
    seller_name = models.CharField(max_length=160, blank=True, default='')
    meter_number = models.CharField(
        max_length=80, null=True, blank=True, default=None, db_index=True,
        help_text='Número de medidor de luz')
    meter_review_status = models.CharField(
        max_length=12, choices=METER_REVIEW_CHOICES, default='pendiente')
    meter_review_notes = models.CharField(max_length=500, blank=True, default='')
    meter_reviewed_by = models.ForeignKey(
        User, null=True, blank=True, on_delete=models.SET_NULL,
        related_name='meter_reviews')
    meter_reviewed_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(
        User, on_delete=models.PROTECT, related_name='contracts_created')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-contracted_on', '-id']
        indexes = [
            models.Index(fields=['customer', 'status']),
            models.Index(fields=['meter_number', 'status']),
        ]


class Sale(models.Model):
    """Venta registrada. total se calcula SIEMPRE en el servidor a partir
    del plan, nunca se acepta del cliente."""
    TYPE_CHOICES = [
        ('internet', 'INTERNET'),
        ('tv', 'TV ANALOGA'),
        ('tv_digital', 'TV DIGITAL'),
        ('combo_analog', 'INTERNET + TV ANALOGA'),
        ('combo_digital', 'INTERNET + TV DIGITAL'),
    ]
    ADDITION_TYPE_CHOICES = [
        ('adicion_internet', 'ADICION INTERNET'),
        ('adicion_tv', 'ADICION TV'),
    ]

    date = models.DateField()
    clientCode = models.CharField(max_length=40)
    clientName = models.CharField(max_length=160)
    customer = models.ForeignKey(
        Customer, null=True, blank=True, on_delete=models.SET_NULL,
        related_name='sales')
    serviceType = models.CharField(max_length=20, choices=TYPE_CHOICES)
    requestType = models.CharField(
        max_length=20, blank=True, default='nuevo_contrato',
        help_text='Codigo de TipoSolicitud; el catalogo vive en esa tabla')
    status = models.CharField(
        max_length=20, choices=SOLICITUD_STATUS_CHOICES,
        null=True, blank=True, default=None,
        help_text='Estado comercial derivado del tipo de solicitud; no lo aporta el cliente')
    coverage_zone = models.ForeignKey(
        CoverageZone, null=True, blank=True, on_delete=models.PROTECT,
        related_name='sales',
        help_text='Zona asociada al servicio o destino de traslado')
    canal_captacion = models.ForeignKey(
        CanalCaptacion, null=True, blank=True, on_delete=models.PROTECT,
        related_name='sales',
        help_text='Canal por el que el cliente conocio el servicio')
    additionType = models.CharField(
        max_length=20, choices=ADDITION_TYPE_CHOICES, blank=True, default='',
        help_text='Sub-tipo de adicion: internet o tv')
    plan = models.ForeignKey(Plan, on_delete=models.PROTECT, related_name='sales')
    planName = models.CharField(
        max_length=120, blank=True, default='',
        help_text='Snapshot del nombre del plan al momento del registro')
    changeReason = models.CharField(
        max_length=120, blank=True, default='',
        help_text='Snapshot del nombre del motivo al momento del registro')
    motivo = models.ForeignKey(
        Motivo, null=True, blank=True, on_delete=models.PROTECT,
        related_name='sales',
        help_text='Motivo del cambio o del retiro, segun la categoria')
    planFrom = models.CharField(max_length=60, blank=True, default='')
    serviceTypeFrom = models.CharField(
        max_length=20, choices=TYPE_CHOICES, null=True, blank=True,
        help_text='Servicio anterior (cambio de plan entre servicios)')
    # PROTECT y no SET_NULL a proposito: si el plan anterior se borrara del
    # catalogo, el movimiento historico perderia su origen sin avisar.
    planFromId = models.ForeignKey(
        Plan, null=True, blank=True, on_delete=models.PROTECT,
        related_name='sales_from', help_text='Plan anterior (cambio de plan)')
    totalFrom = models.DecimalField(
        max_digits=12, decimal_places=2, null=True, blank=True)
    notes = models.CharField(max_length=255, blank=True, default='')
    total = models.DecimalField(max_digits=12, decimal_places=2)
    version = models.PositiveIntegerField(default=1)
    promotion = models.ForeignKey(
        Promotion, null=True, blank=True, on_delete=models.SET_NULL,
        related_name='sales', help_text='Promocion utilizada (snapshot)')
    promotion_name = models.CharField(
        max_length=120, blank=True, default='',
        help_text='Nombre de la promocion al momento del registro')
    applied_installation = models.DecimalField(
        max_digits=12, decimal_places=2, null=True, blank=True,
        help_text='Precio de instalacion aplicado')
    applied_monthly = models.DecimalField(
        max_digits=12, decimal_places=2, null=True, blank=True,
        help_text='Mensualidad aplicada')
    equipment_retained = models.BooleanField(
        null=True, blank=True,
        help_text='Si la recontratacion conserva el router/ONU')
    requires_technical_visit = models.BooleanField(
        null=True, blank=True,
        help_text='Si la recontratacion requiere una visita tecnica')
    debt_applies = models.BooleanField(
        default=False,
        help_text='Si la recontratacion incluye un adeudo pendiente')
    debt_amount = models.DecimalField(
        max_digits=12, decimal_places=2, default=0,
        help_text='Adeudo registrado al momento de la recontratacion')
    equipment_delivered = models.BooleanField(
        null=True, blank=True,
        help_text='Si el cliente entrego equipo durante el retiro')
    equipment_serial = models.CharField(
        max_length=255, blank=True, default='',
        help_text='Serie del equipo declarado en el retiro')
    equipment_recovery_required = models.BooleanField(
        default=False,
        help_text='Indica que el equipo debe recuperarse posteriormente del domicilio')
    equipment_recovery_status = models.CharField(
        max_length=24,
        choices=[
            ('not_required', 'No requiere recuperación'),
            ('pending', 'Pendiente de recuperación'),
        ],
        default='not_required',
        help_text='Estado inicial preparado para la futura gestión operativa')
    scheduled_return_date = models.DateField(
        null=True, blank=True,
        help_text='Fecha prevista de retorno para una baja temporal; solo informativa')
    createdBy = models.ForeignKey(
        User, on_delete=models.PROTECT, related_name='sales_created')
    seller_user = models.ForeignKey(
        User, null=True, blank=True, on_delete=models.SET_NULL,
        related_name='sales_as_seller')
    seller_name = models.CharField(
        max_length=160, blank=True, default='',
        help_text='Snapshot histórico del vendedor responsable')
    lastEditedBy = models.ForeignKey(
        User, null=True, blank=True, on_delete=models.SET_NULL,
        related_name='sales_edited')
    lastEditedAt = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    deleted_at = models.DateTimeField(
        null=True, blank=True,
        help_text='Fecha de baja logica; el movimiento se conserva para auditoria')

    class Meta:
        ordering = ['-date', '-id']

    def __str__(self):
        return f'{self.date} {self.clientName}'


class CustomerEquipment(models.Model):
    """Equipo ONU asociado a un cliente y, cuando existe, a un contrato."""
    REVIEW_CHOICES = [
        ('pending', 'Pendiente de revisión'),
        ('verified', 'Verificado'),
        ('conflict', 'Requiere revisión'),
    ]

    customer = models.ForeignKey(
        Customer, on_delete=models.PROTECT, related_name='equipment_assignments')
    contract = models.ForeignKey(
        Contract, null=True, blank=True, on_delete=models.PROTECT,
        related_name='equipment_assignments')
    mac_address = models.CharField(max_length=80, db_index=True)
    brand = models.CharField(max_length=120, blank=True, default='')
    model = models.CharField(max_length=120, blank=True, default='')
    equipment_type = models.CharField(max_length=120, blank=True, default='')
    status = models.CharField(max_length=40, blank=True, default='')
    assignment_status = models.CharField(
        max_length=20, choices=REVIEW_CHOICES, default='pending')
    source = models.CharField(max_length=20, default='softv')
    source_row = models.PositiveIntegerField(null=True, blank=True)
    notes = models.CharField(max_length=500, blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-updated_at', '-id']
        constraints = [
            models.UniqueConstraint(
                fields=['customer', 'mac_address'],
                name='unique_customer_equipment_mac',
            ),
        ]
        indexes = [
            models.Index(fields=['contract', 'assignment_status']),
            models.Index(fields=['mac_address', 'assignment_status']),
        ]


class SaleIdempotencyKey(models.Model):
    """Resultado de un POST de venta protegido contra reintentos."""
    STATUS_CHOICES = [
        ('processing', 'En proceso'),
        ('completed', 'Completado'),
    ]

    user = models.ForeignKey(
        User, on_delete=models.PROTECT, related_name='sale_idempotency_keys')
    key = models.CharField(max_length=128)
    status = models.CharField(max_length=12, choices=STATUS_CHOICES)
    response_payload = models.JSONField(default=dict)
    response_status = models.PositiveSmallIntegerField(default=201)
    sale = models.ForeignKey(
        Sale, null=True, blank=True, on_delete=models.PROTECT,
        related_name='idempotency_keys')
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['user', 'key'], name='unique_sale_idempotency_user_key')
        ]
        indexes = [models.Index(fields=['expires_at'])]


class InventarioMovimiento(models.Model):
    """Cola de movimientos físicos vinculados a una solicitud comercial."""
    TIPO_DEVOLUCION_DECLARADA = 'DEVOLUCION_DECLARADA'
    ESTADO_PENDIENTE = 'PENDIENTE_RECEPCION'
    ESTADO_CONFIRMADO = 'RECEPCION_CONFIRMADA'

    sale = models.ForeignKey(
        Sale, on_delete=models.PROTECT, related_name='inventario_movimientos')
    serie = models.CharField(max_length=255)
    tipo = models.CharField(max_length=40, default=TIPO_DEVOLUCION_DECLARADA)
    estado = models.CharField(max_length=40, default=ESTADO_PENDIENTE)
    created_by = models.ForeignKey(
        User, on_delete=models.PROTECT, related_name='inventario_movimientos_created')
    created_at = models.DateTimeField(auto_now_add=True)
    confirmed_by = models.ForeignKey(
        User, null=True, blank=True, on_delete=models.SET_NULL,
        related_name='inventario_movimientos_confirmed')
    confirmed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        indexes = [models.Index(fields=['serie', 'estado'])]


class AuditLog(models.Model):
    """Registro append-only de acciones sensibles del sistema."""
    actor = models.ForeignKey(
        User, null=True, blank=True, on_delete=models.SET_NULL,
        related_name='audit_events')
    action = models.CharField(max_length=40)
    entity = models.CharField(max_length=60)
    entity_id = models.CharField(max_length=80)
    module = models.CharField(max_length=60, blank=True, default='')
    request_id = models.CharField(max_length=64, blank=True, default='')
    outcome = models.CharField(
        max_length=12, default='success',
        choices=[('success', 'Éxito'), ('failure', 'Fallo')])
    user_agent = models.CharField(max_length=255, blank=True, default='')
    before = models.JSONField(default=dict)
    after = models.JSONField(default=dict)
    ip = models.GenericIPAddressField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at', '-id']
        indexes = [
            models.Index(fields=['entity', 'entity_id']),
            models.Index(fields=['actor', 'created_at']),
            models.Index(fields=['module', 'created_at']),
            models.Index(fields=['action', 'created_at']),
        ]


class AtencionCatalogo(models.Model):
    """Catálogo administrable usado por el módulo de atenciones."""
    TYPE_CHOICES = [
        ('attention_type', 'Tipo de atención'),
        ('classification', 'Clasificación'),
        ('channel', 'Canal'),
        ('support_action', 'Acción de soporte'),
    ]

    catalog_type = models.CharField(max_length=24, choices=TYPE_CHOICES)
    code = models.SlugField(max_length=60)
    name = models.CharField(max_length=120)
    description = models.CharField(max_length=255, blank=True, default='')
    active = models.BooleanField(default=True)
    sort_order = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['catalog_type', 'sort_order', 'name', 'id']
        constraints = [
            models.UniqueConstraint(
                fields=['catalog_type', 'code'],
                name='unique_atencion_catalog_type_code',
            ),
        ]

    def __str__(self):
        return self.name


class Atencion(models.Model):
    """Atención registrada por un agente de Call Center."""
    STATUS_CHOICES = [
        ('open', 'Abierta'),
        ('finished', 'Finalizada'),
        ('cancelled', 'Cancelada'),
    ]

    id = models.UUIDField(default=uuid.uuid4, primary_key=True, editable=False)
    registered_by = models.ForeignKey(
        User, on_delete=models.PROTECT, related_name='atenciones_registradas')
    agent = models.ForeignKey(
        User, on_delete=models.PROTECT, related_name='atenciones_asignadas')
    customer = models.ForeignKey(
        Customer, null=True, blank=True, on_delete=models.SET_NULL,
        related_name='atenciones')
    customer_code = models.CharField(max_length=40, blank=True, default='')
    customer_name = models.CharField(max_length=160, blank=True, default='')
    contract = models.ForeignKey(
        Contract, null=True, blank=True, on_delete=models.SET_NULL,
        related_name='atenciones')
    service_type = models.CharField(
        max_length=20, blank=True, default='',
        help_text='Snapshot del tipo de servicio al registrar la atención')
    plan = models.ForeignKey(
        Plan, null=True, blank=True, on_delete=models.PROTECT,
        related_name='atenciones')
    plan_name = models.CharField(
        max_length=120, blank=True, default='',
        help_text='Snapshot del nombre del plan al registrar la atención')
    attention_type = models.ForeignKey(
        AtencionCatalogo, on_delete=models.PROTECT,
        related_name='atenciones_por_tipo')
    classification = models.ForeignKey(
        AtencionCatalogo, on_delete=models.PROTECT,
        related_name='atenciones_por_clasificacion')
    channel = models.ForeignKey(
        AtencionCatalogo, on_delete=models.PROTECT,
        related_name='atenciones_por_canal')
    notes = models.TextField(blank=True, default='')
    started_at = models.DateTimeField(null=True, blank=True)
    ended_at = models.DateTimeField(null=True, blank=True)
    duration_seconds = models.PositiveIntegerField(null=True, blank=True)
    status = models.CharField(
        max_length=12, choices=STATUS_CHOICES, default='open')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['agent', 'status']),
            models.Index(fields=['created_at']),
            models.Index(fields=['channel', 'created_at']),
            models.Index(fields=['service_type', 'created_at']),
            models.Index(fields=['plan', 'created_at']),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=['agent'],
                condition=models.Q(status='open'),
                name='unique_open_atencion_per_agent',
            ),
        ]


class AtencionAccion(models.Model):
    """Acción de soporte ejecutada durante una atención."""
    atencion = models.ForeignKey(
        Atencion, on_delete=models.CASCADE, related_name='acciones')
    action = models.ForeignKey(
        AtencionCatalogo, on_delete=models.PROTECT,
        related_name='acciones_ejecutadas')
    executed_by = models.ForeignKey(
        User, on_delete=models.PROTECT, related_name='acciones_de_atencion')
    notes = models.CharField(max_length=500, blank=True, default='')
    executed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-executed_at', '-id']
        constraints = [
            models.UniqueConstraint(
                fields=['atencion', 'action'],
                name='unique_action_per_atencion',
            ),
        ]


class AtencionIdempotencyKey(models.Model):
    """Garantiza que reintentar el inicio no cree otro ticket."""
    user = models.ForeignKey(
        User, on_delete=models.PROTECT, related_name='atenciones_idempotency_keys')
    key = models.CharField(max_length=128)
    atencion = models.ForeignKey(
        Atencion, on_delete=models.PROTECT, related_name='idempotency_keys')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['user', 'key'],
                name='unique_atencion_idempotency_user_key',
            ),
        ]


class PagoAtendido(models.Model):
    """Registro informativo de un pago reportado al Call Center."""
    atencion = models.ForeignKey(
        Atencion, null=True, blank=True, on_delete=models.SET_NULL,
        related_name='pagos')
    registered_by = models.ForeignKey(
        User, on_delete=models.PROTECT, related_name='pagos_atendidos')
    customer = models.ForeignKey(
        Customer, null=True, blank=True, on_delete=models.SET_NULL,
        related_name='pagos_atendidos')
    customer_code = models.CharField(max_length=40, blank=True, default='')
    customer_name = models.CharField(max_length=160, blank=True, default='')
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    paid_on = models.DateField()
    payment_channel = models.CharField(max_length=80, blank=True, default='')
    reference = models.CharField(max_length=120, blank=True, default='')
    notes = models.TextField(blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-paid_on', '-id']


class CustomerLocation(models.Model):
    """Ubicación vigente y fotografía de fachada de un cliente."""
    SOURCE_GPS = 'gps'
    SOURCE_MAPS_URL = 'maps_url'
    SOURCE_CHOICES = [
        (SOURCE_GPS, 'GPS'),
        (SOURCE_MAPS_URL, 'URL de Google Maps'),
    ]

    customer = models.OneToOneField(
        Customer, on_delete=models.PROTECT, related_name='location')
    photo_path = models.CharField(max_length=500)
    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    accuracy_meters = models.DecimalField(
        max_digits=8, decimal_places=2, null=True, blank=True)
    captured_at = models.DateTimeField(null=True, blank=True)
    maps_url = models.URLField(max_length=1000, blank=True, default='')
    source = models.CharField(max_length=12, choices=SOURCE_CHOICES)
    created_by = models.ForeignKey(
        User, on_delete=models.PROTECT, related_name='customer_locations_created')
    updated_by = models.ForeignKey(
        User, on_delete=models.PROTECT, related_name='customer_locations_updated')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        indexes = [
            models.Index(fields=['customer', 'updated_at']),
            models.Index(fields=['updated_by', 'updated_at']),
        ]


class CustomerLocationHistory(models.Model):
    """Snapshot append-only de cada alta o actualización de ubicación."""
    CREATED = 'created'
    UPDATED = 'updated'
    CHANGE_CHOICES = [(CREATED, 'Creación'), (UPDATED, 'Actualización')]

    location = models.ForeignKey(
        CustomerLocation, on_delete=models.PROTECT, related_name='history')
    changed_by = models.ForeignKey(
        User, on_delete=models.PROTECT, related_name='customer_location_changes')
    change_type = models.CharField(max_length=12, choices=CHANGE_CHOICES)
    previous_photo_path = models.CharField(max_length=500, blank=True, default='')
    new_photo_path = models.CharField(max_length=500)
    previous_latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    previous_longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    previous_accuracy_meters = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True)
    previous_maps_url = models.URLField(max_length=1000, blank=True, default='')
    previous_source = models.CharField(max_length=12, blank=True, default='')
    new_latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    new_longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    new_accuracy_meters = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True)
    new_maps_url = models.URLField(max_length=1000, blank=True, default='')
    new_source = models.CharField(max_length=12)
    changed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-changed_at', '-id']
        indexes = [
            models.Index(fields=['location', 'changed_at']),
            models.Index(fields=['changed_by', 'changed_at']),
        ]


class LoginAttempt(models.Model):
    """Intento de inicio de sesión para límite de fuerza bruta.

    Se guarda en base de datos, no en memoria, porque Render ejecuta dos
    workers y un contador local no se compartiría.
    """
    username = models.CharField(max_length=120, db_index=True)
    ip = models.GenericIPAddressField(null=True, blank=True, db_index=True)
    successful = models.BooleanField(default=False)
    user_agent = models.CharField(max_length=255, blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ['-created_at', '-id']


class TrasladoExterno(models.Model):
    """Detalle comercial de un traslado, separado del flujo operativo."""
    STATUS_CHOICES = [
        ('recibido', 'Recibido'),
        ('pendiente_ubicacion', 'Pendiente de ubicación'),
        ('pendiente_operativa', 'Pendiente de Operaciones'),
    ]

    sale = models.OneToOneField(
        Sale, on_delete=models.PROTECT, related_name='traslado_externo')
    customer = models.ForeignKey(
        Customer, on_delete=models.PROTECT, related_name='external_transfers')
    tariff = models.ForeignKey(
        TarifaTraslado, on_delete=models.PROTECT, related_name='transfers')
    tariff_amount = models.DecimalField(max_digits=12, decimal_places=2)
    current_address = models.CharField(max_length=255, blank=True, default='')
    new_address = models.CharField(max_length=255)
    zone = models.CharField(max_length=120, blank=True, default='')
    references = models.CharField(max_length=500, blank=True, default='')
    has_physical_sketch = models.BooleanField()
    status = models.CharField(
        max_length=24, choices=STATUS_CHOICES, default='recibido')
    created_by = models.ForeignKey(
        User, on_delete=models.PROTECT, related_name='external_transfers_created')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at', '-id']

    def __str__(self):
        return f'Traslado {self.sale_id} - {self.customer.code}'


class Backup(models.Model):
    """Metadatos de una copia de seguridad. NUNCA almacena el archivo:
    el dump se genera en un temporal, se transmite al navegador y se
    borra. Aqui solo queda constancia de la operacion."""
    TYPE_CHOICES = [('automatic', 'Automatico'), ('manual', 'Manual')]
    STATUS_CHOICES = [
        ('pending', 'Pendiente'),
        ('running', 'En proceso'),
        ('success', 'Completado'),
        ('failed', 'Fallido'),
    ]
    FORMAT_CHOICES = [
        ('dump', 'PostgreSQL dump (pg_dump)'),
        ('sqlite3', 'SQLite'),
        ('json', 'JSON (solo desarrollo)'),
    ]

    filename = models.CharField(max_length=255)
    backup_type = models.CharField(max_length=10, choices=TYPE_CHOICES)
    status = models.CharField(
        max_length=10, choices=STATUS_CHOICES, default='pending')
    backup_format = models.CharField(
        max_length=10, choices=FORMAT_CHOICES, default='dump')
    created_at = models.DateTimeField(auto_now_add=True)
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)
    size = models.BigIntegerField(default=0)
    storage_path = models.CharField(max_length=500, blank=True, default='')
    checksum = models.CharField(max_length=64, blank=True, default='')
    verified = models.BooleanField(
        default=False,
        help_text='La integridad del archivo fue verificada tras generarse')
    error_message = models.CharField(max_length=500, blank=True, default='')
    created_by = models.ForeignKey(
        User, null=True, blank=True, on_delete=models.SET_NULL,
        related_name='backups')

    class Meta:
        ordering = ['-created_at']
        constraints = [
            # Garantiza un solo respaldo en curso. Es la unica proteccion
            # fiable: el transaction pooler de Supabase (puerto 6543) no
            # soporta bloqueos consultivos, y Render usa 2 workers.
            models.UniqueConstraint(
                fields=['status'],
                condition=models.Q(status='running'),
                name='backup_unico_en_proceso',
            ),
        ]

    def __str__(self):
        return f'{self.filename} ({self.get_backup_type_display()})'
