"""Reglas del dominio de servicios de GO VISTA.

Este modulo es la unica fuente de verdad para el mapeo entre el tipo de
servicio (5 valores, granular) y el tipo de plan (3 valores, familiar).
Antes el mapeo estaba duplicado en reports.py, serializers.py, SaleForm.js
y SalesList.js, y cualquier ajuste habia que aplicarlo en cuatro lugares.
"""

# Tipo de servicio: 5 valores. Es lo que se registra en cada movimiento.
SERVICE_TYPE_LABELS = {
    'internet': 'INTERNET',
    'tv': 'TV ANALOGA',
    'tv_digital': 'TV DIGITAL',
    'combo_analog': 'INTERNET + TV ANALOGA',
    'combo_digital': 'INTERNET + TV DIGITAL',
}

# Familia de servicio a la que pertenece cada tipo. El catalogo de planes
# solo distingue tres familias, asi que un plan no puede decir si su combo
# es analogico o digital: eso solo vive en el tipo de servicio del movimiento.
SERVICE_TYPE_FAMILY = {
    'internet': 'internet',
    'tv': 'tv',
    'tv_digital': 'tv',
    'combo_analog': 'combo',
    'combo_digital': 'combo',
}

SERVICE_FAMILY_LABELS = {
    'internet': 'INTERNET',
    'tv': 'TV',
    'combo': 'COMBO',
}

# Etiquetas cortas para distinguir la variante dentro de una misma familia.
# La columna PLAN ya muestra el nombre del plan; estas etiquetas son solo
# para la columna SERVICIO cuando cambia analogico <-> digital.
SERVICE_VARIANT_LABELS = {
    'internet': 'INTERNET',
    'tv': 'TV ANALÓGICA',
    'tv_digital': 'TV DIGITAL',
    'combo_analog': 'COMBO ANALÓGICO',
    'combo_digital': 'COMBO DIGITAL',
}

PLAN_EMPTY = '—'

# Servicio -> tipo de plan que ese servicio puede contratar.
SERVICE_TYPE_TO_PLAN_TYPE = {
    'internet': 'internet',
    'tv': 'tv',
    'tv_digital': 'tv',
    'combo_analog': 'combo',
    'combo_digital': 'combo',
}

# ------------------------------------------------------------------
# Tipos de solicitud
#
# El catalogo vive en la tabla TipoSolicitud, no aqui. Lo que este
# modulo fija es el significado de cada MODO, que es lo que decide el
# cobro: un tipo nuevo no elige sus reglas, elige un modo de esta lista.
#
# Los literales se repiten aqui a proposito. domain.py no importa models
# para poder cargarse sin el app registry (migraciones, imports tardios).
# Si se agrega un modo, sale una migracion.
MODO_NUEVO = 'nuevo'
MODO_RETIRO = 'retiro'
MODO_BAJA_TEMPORAL = 'baja_temporal'
MODO_CAMBIO_PLAN = 'cambio_plan'
MODO_ADICION = 'adicion'
MODO_TRASLADO = 'traslado'
MODO_SIMPLE = 'simple'

# Estado comercial del movimiento. Se persiste en Sale; los estados operativos
# futuros (por ejemplo, reinstalado) se podrán ampliar aquí sin que el cliente
# pueda enviar valores arbitrarios.
SOLICITUD_STATUS_CONTRATADO = 'contratado'
SOLICITUD_STATUS_RECONTRATADO = 'recontratado'
SOLICITUD_STATUS_CAMBIADO = 'cambiado'
SOLICITUD_STATUS_RETIRADO = 'retirado'
SOLICITUD_STATUS_BAJA_TEMPORAL = 'baja_temporal'
SOLICITUD_STATUS_CHOICES = (
    (SOLICITUD_STATUS_CONTRATADO, 'Contratado'),
    (SOLICITUD_STATUS_RECONTRATADO, 'Recontratado'),
    (SOLICITUD_STATUS_CAMBIADO, 'Cambiado'),
    (SOLICITUD_STATUS_RETIRADO, 'Retirado'),
    (SOLICITUD_STATUS_BAJA_TEMPORAL, 'Baja temporal'),
)


def movement_status_for_request_type(request_type, catalog=None):
    """Devuelve el estado comercial inicial de un movimiento.

    Las recontrataciones tienen un estado comercial propio. El estado
    operativo futuro ``Reinstalado`` todavía no se implementa.
    """
    if request_type == 'recontratacion':
        return SOLICITUD_STATUS_RECONTRATADO
    mode = request_type_mode(request_type, catalog)
    return {
        MODO_NUEVO: SOLICITUD_STATUS_CONTRATADO,
        MODO_CAMBIO_PLAN: SOLICITUD_STATUS_CAMBIADO,
        MODO_RETIRO: SOLICITUD_STATUS_RETIRADO,
        MODO_BAJA_TEMPORAL: SOLICITUD_STATUS_BAJA_TEMPORAL,
    }.get(mode)


def plan_is_selectable(plan, mode=None, request_type=None):
    """Fuente unica para decidir si un plan puede usarse en un movimiento.

    Un plan inactivo nunca se ofrece. Los planes legacy se conservan para
    retiros, bajas temporales y traslados, y pueden ser el plan anterior
    de un cambio; nunca son destino de un cambio ni de un alta. Si no se
    conoce el modo, se aplica la regla comercial segura: solo planes actuales.
    """
    if plan is None or not plan.active:
        return False
    if mode == MODO_TRASLADO or request_type == 'traslado_externo':
        return True
    return mode in (MODO_RETIRO, MODO_BAJA_TEMPORAL) or not plan.legacy

# El cliente ya tiene el servicio instalado: no se cobra instalacion.
MODOS_SOLO_MENSUAL = (MODO_RETIRO, MODO_BAJA_TEMPORAL, MODO_ADICION, MODO_CAMBIO_PLAN)
# Cuentan como instalacion en el dashboard.
MODOS_INSTALACION = (MODO_NUEVO,)

# ------------------------------------------------------------------
# Motivos
#
# Un motivo solo aplica a un cambio de plan o a un retiro. La categoria
# del motivo tiene que coincidir con el modo del movimiento; este mapeo
# es la unica traduccion entre ambos conceptos.
MOTIVO_CAMBIO = 'cambio'
MOTIVO_RETIRO = 'retiro'

MODO_A_MOTIVO_CATEGORIA = {
    MODO_CAMBIO_PLAN: MOTIVO_CAMBIO,
    MODO_RETIRO: MOTIVO_RETIRO,
    MODO_BAJA_TEMPORAL: MOTIVO_RETIRO,
}


def motivo_categoria_de_modo(mode):
    """Categoria de motivo que corresponde a un modo, o None si no lleva."""
    return MODO_A_MOTIVO_CATEGORIA.get(mode)


def request_type_catalog():
    """Todos los tipos de solicitud como {code: TipoSolicitud}.

    Una sola consulta. Los llamadores que recorren muchas ventas la
    generan una vez y la pasan por parametro, para no repetirla por fila.
    """
    from .models import TipoSolicitud

    return {tipo.code: tipo for tipo in TipoSolicitud.objects.all()}


def request_type_mode(code, catalog=None):
    """Modo de un tipo de solicitud.

    Un code que no esta en el catalogo cae en SIMPLE, o sea sin reglas
    especiales. No deberia ocurrir: la migracion siembra los tipos que ya
    usaban ventas y el borrado esta bloqueado si hay movimientos, asi
    que solo un alta con un code duplicado llegaria aqui.
    """
    if catalog is None:
        catalog = request_type_catalog()
    tipo = catalog.get(code)
    return tipo.modo if tipo is not None else MODO_SIMPLE


def request_type_label(code, catalog=None):
    """Nombre visible del tipo, en mayusculas como los reportes."""
    if catalog is None:
        catalog = request_type_catalog()
    tipo = catalog.get(code)
    if tipo is not None:
        return (tipo.nombre or '').upper()
    return code or ''


def codes_with_modes(modes, catalog=None):
    """Codigos de los tipos cuyo modo esta en modes."""
    if catalog is None:
        catalog = request_type_catalog()
    return [code for code, tipo in catalog.items() if tipo.modo in modes]


def sale_request_mode(sale, catalog=None):
    return request_type_mode(sale.requestType, catalog)

ADDITION_TYPE_LABELS = {
    'adicion_internet': 'ADICION INTERNET',
    'adicion_tv': 'ADICION TV',
}


def service_type_to_plan_type(service_type):
    """Tipo de plan que corresponde a un tipo de servicio, o None."""
    return SERVICE_TYPE_TO_PLAN_TYPE.get(service_type)


def service_family_label(family):
    return SERVICE_FAMILY_LABELS.get(family, family or '')


def previous_service_family(sale):
    """Familia del servicio anterior de un movimiento.

    Se toma de serviceTypeFrom cuando el operador lo registro. En los
    movimientos anteriores a esa columna, y en los que quedaron sin valor,
    se deduce del plan anterior, que siempre estuvo almacenado como FK.
    """
    if sale.serviceTypeFrom:
        return SERVICE_TYPE_FAMILY.get(sale.serviceTypeFrom)
    if sale.planFromId:
        return sale.planFromId.type
    return None


def _plan_label(plan, snapshot=''):
    """Nombre historico del plan, con el snapshot como fuente principal."""
    label = (snapshot or '').strip()
    if label:
        return label
    return (plan.label if plan is not None else '') or ''


def sale_plan_labels(sale, catalog=None):
    """Devuelve (plan anterior, plan actual) para el reporte.

    - Cambio de plan: el anterior sale del snapshot `planFrom` y el actual
      del snapshot `planName`, con el catalogo como respaldo.
    - Retiro / baja temporal: el unico plan del movimiento es el que tenia
      el cliente antes de retirarse, por eso se muestra en la columna actual
      que usa el reporte.
    - Altas, adiciones y demas: no tienen plan anterior.
    """
    mode = request_type_mode(sale.requestType, catalog)
    current = _plan_label(getattr(sale, 'plan', None),
                         getattr(sale, 'planName', ''))

    if mode in (MODO_RETIRO, MODO_BAJA_TEMPORAL):
        return PLAN_EMPTY, current or PLAN_EMPTY

    if mode == MODO_CAMBIO_PLAN:
        previous = _plan_label(getattr(sale, 'planFromId', None),
                              getattr(sale, 'planFrom', ''))
        return previous or PLAN_EMPTY, current or PLAN_EMPTY

    return PLAN_EMPTY, current or PLAN_EMPTY


def is_service_change(sale, catalog=None):
    """True si el movimiento cambia de familia de servicio.

    Las adiciones también son cambios de servicio: por ejemplo,
    INTERNET -> COMBO. La etiqueta administrativa sigue siendo ``adicion``;
    esta función solo expresa el movimiento real entre familias.
    """
    if request_type_mode(sale.requestType, catalog) not in (
            MODO_CAMBIO_PLAN, MODO_ADICION):
        return False
    previous = previous_service_family(sale)
    current = SERVICE_TYPE_FAMILY.get(sale.serviceType)
    return bool(previous and current and previous != current)


def sale_service_label(sale, catalog=None):
    """Texto de la columna SERVICIO.

    En un cambio de plan o adición se muestra la conversión. Si cambia la familia se
    usan las etiquetas de familia (COMBO -> INTERNET); si solo cambia la
    variante dentro de la misma familia se usan etiquetas cortas
    (COMBO ANALOGICO -> COMBO DIGITAL). En el resto de movimientos se deja
    el nombre del servicio tal como estaba.
    """
    current_label = SERVICE_TYPE_LABELS.get(
        sale.serviceType, sale.serviceType or '')
    if request_type_mode(sale.requestType, catalog) not in (
            MODO_CAMBIO_PLAN, MODO_ADICION):
        return current_label

    previous_type = sale.serviceTypeFrom or None
    current_type = sale.serviceType or None
    previous_family = (SERVICE_TYPE_FAMILY.get(previous_type)
                       if previous_type else previous_service_family(sale))
    current_family = SERVICE_TYPE_FAMILY.get(current_type)

    if previous_family and current_family and previous_family != current_family:
        return (f'{service_family_label(previous_family)} → '
                f'{service_family_label(current_family)}')

    if (previous_type and current_type
            and previous_type != current_type):
        return (f'{SERVICE_VARIANT_LABELS.get(previous_type, previous_type)} → '
                f'{SERVICE_VARIANT_LABELS.get(current_type, current_type)}')

    return current_label
