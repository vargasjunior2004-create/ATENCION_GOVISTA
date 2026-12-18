"""Edición completa de solicitudes reutilizando el formulario de registro.

Cubre la carga del detalle, la actualización de todos los campos y la
conservación de las relaciones (cliente, contrato, traslado e inventario)
sin duplicar registros.
"""

from datetime import date, timedelta
from decimal import Decimal

from django.test import Client, TestCase
from django.utils import timezone

from .models import (
    CanalCaptacion, Contract, CoverageZone, InventarioMovimiento,
    Motivo, Plan, Role, Sale, TarifaTraslado, TemporaryAssignment,
    TemporaryFunction, TrasladoExterno, User, UserRole,
)


class EdicionSolicitudTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.admin = self._user('edit_admin', 'admin')
        self.lead = self._user('edit_lead')
        self.seller = self._user('edit_seller', 'ventas')
        self._attach_role(self.lead, 'jefe-comercial')

        self.plan = Plan.objects.create(
            code='EDIT-PLAN', label='Plan edición', type='internet',
            monthly=Decimal('200'), installation=Decimal('100'), active=True)
        self.previous_plan = Plan.objects.create(
            code='EDIT-OLD', label='Plan anterior edición', type='combo',
            monthly=Decimal('150'), installation=Decimal('0'), active=True)
        self.zone = CoverageZone.objects.get(normalized_name='villa busch')
        self.canal_facebook = CanalCaptacion.objects.get(
            nombre_normalizado='facebook')
        self.canal_tiktok = CanalCaptacion.objects.get(
            nombre_normalizado='tiktok')
        self.motivo_cambio = Motivo.objects.create(
            categoria='cambio', nombre='CAMBIO EDITADO', activo=True)
        self.motivo_retiro = Motivo.objects.create(
            categoria='retiro', nombre='RETIRO EDITADO', activo=True)
        self.tariff = TarifaTraslado.objects.get(service_type='internet')

    def _user(self, name, legacy_role=''):
        user = User.objects.create(name=name, password='', role=legacy_role)
        user.set_password('pass1')
        user.save()
        return user

    @staticmethod
    def _attach_role(user, code):
        UserRole.objects.create(user=user, role=Role.objects.get(code=code))

    def _auth(self, user=None):
        user = user or self.admin
        response = self.client.post(
            '/api/auth/login', {'name': user.name, 'password': 'pass1'},
            content_type='application/json')
        self.assertEqual(response.status_code, 200, response.content)
        return {'HTTP_AUTHORIZATION': f'Bearer {response.json()["token"]}'}

    def _create_contract(self, code='EDIT-1'):
        response = self.client.post(
            '/api/sales', {
                'date': date.today().isoformat(),
                'clientCode': code,
                'clientName': f'CLIENTE {code}',
                'clientCi': '123456',
                'clientPhone': '70000000',
                'serviceType': 'internet',
                'requestType': 'nuevo_contrato',
                'planId': self.plan.id,
                'coverageZoneId': self.zone.id,
                'canalCaptacionId': self.canal_facebook.id,
                'meterNumber': 'MED-1',
            }, content_type='application/json', **self._auth())
        self.assertEqual(response.status_code, 201, response.content)
        return Sale.objects.get(id=response.json()['id'])

    def test_detalle_expone_todos_los_campos_del_formulario(self):
        sale = self._create_contract()

        response = self.client.get(
            f'/api/sales/{sale.id}', **self._auth(self.lead))
        self.assertEqual(response.status_code, 200, response.content)
        data = response.json()
        for key in (
                'customerId', 'clientCi', 'clientPhone', 'meterNumber',
                'coverageZoneId', 'canalCaptacionId', 'transferTariffId',
                'promotionDetail', 'version'):
            self.assertIn(key, data)
        self.assertEqual(data['clientCi'], '123456')
        self.assertEqual(data['clientPhone'], '70000000')
        self.assertEqual(data['meterNumber'], 'MED-1')
        self.assertEqual(data['coverageZoneId'], self.zone.id)
        self.assertEqual(data['canalCaptacionId'], self.canal_facebook.id)
        self.assertEqual(data['version'], 1)

    def test_permisos_de_edicion_coinciden_con_el_backend(self):
        sale = self._create_contract()

        forbidden = self.client.get(
            f'/api/sales/{sale.id}', **self._auth(self.seller))
        self.assertEqual(forbidden.status_code, 403)

        allowed = self.client.put(
            f'/api/sales/{sale.id}',
            {'notes': 'EDITADO POR JEFE COMERCIAL'},
            content_type='application/json', **self._auth(self.lead))
        self.assertEqual(allowed.status_code, 200, allowed.content)

    def test_edicion_completa_actualiza_cliente_contrato_y_canal(self):
        sale = self._create_contract()
        payload = {
            'date': sale.date.isoformat(),
            'clientCode': sale.clientCode,
            'clientName': 'CLIENTE ACTUALIZADO',
            'clientCi': '999888',
            'clientPhone': '71111111',
            'serviceType': 'internet',
            'requestType': 'nuevo_contrato',
            'planId': self.plan.id,
            'coverageZoneId': self.zone.id,
            'canalCaptacionId': self.canal_tiktok.id,
            'meterNumber': 'MED-EDITADO',
            'notes': 'NOTA NUEVA',
            'version': sale.version,
        }
        response = self.client.put(
            f'/api/sales/{sale.id}', payload,
            content_type='application/json', **self._auth())
        self.assertEqual(response.status_code, 200, response.content)

        sale.refresh_from_db()
        customer = sale.customer
        contract = Contract.objects.get(sale=sale)
        self.assertEqual(sale.clientName, 'CLIENTE ACTUALIZADO')
        self.assertEqual(sale.notes, 'NOTA NUEVA')
        self.assertEqual(sale.canal_captacion_id, self.canal_tiktok.id)
        self.assertEqual(customer.name, 'CLIENTE ACTUALIZADO')
        self.assertEqual(customer.ci, '999888')
        self.assertEqual(customer.phone, '71111111')
        self.assertEqual(contract.customer_id, customer.id)
        self.assertEqual(contract.meter_number, 'MED-EDITADO')
        self.assertEqual(Contract.objects.filter(sale=sale).count(), 1)
        self.assertEqual(Sale.objects.filter(id=sale.id).count(), 1)
        self.assertEqual(sale.version, 2)

    def test_put_parcial_no_borra_datos_del_registro(self):
        sale = self._create_contract()
        response = self.client.put(
            f'/api/sales/{sale.id}', {'notes': 'SOLO NOTA'},
            content_type='application/json', **self._auth())
        self.assertEqual(response.status_code, 200, response.content)

        sale.refresh_from_db()
        self.assertEqual(sale.canal_captacion_id, self.canal_facebook.id)
        self.assertEqual(sale.coverage_zone_id, self.zone.id)
        self.assertEqual(sale.customer.ci, '123456')
        self.assertEqual(
            Contract.objects.get(sale=sale).meter_number, 'MED-1')

    def test_cambio_de_tipo_conserva_cliente_y_contrato(self):
        sale = self._create_contract()
        customer_id = sale.customer_id
        response = self.client.put(
            f'/api/sales/{sale.id}', {
                'clientCode': sale.clientCode,
                'clientName': sale.clientName,
                'serviceType': 'internet',
                'requestType': 'cambio_plan',
                'planId': self.plan.id,
                'planFromId': self.previous_plan.id,
                'serviceTypeFrom': 'combo_analog',
                'motivoId': self.motivo_cambio.id,
                'notes': 'CAMBIO DE TIPO',
            }, content_type='application/json', **self._auth())
        self.assertEqual(response.status_code, 200, response.content)

        sale.refresh_from_db()
        self.assertEqual(Sale.objects.count(), 1)
        self.assertEqual(sale.customer_id, customer_id)
        self.assertIsNone(sale.canal_captacion_id)
        self.assertTrue(Contract.objects.filter(sale=sale).exists())
        self.assertIsNotNone(sale.motivo_id)

    def test_edicion_retiro_actualiza_el_mismo_movimiento_de_inventario(self):
        response = self.client.post(
            '/api/sales', {
                'date': date.today().isoformat(),
                'clientCode': 'EDIT-RET',
                'clientName': 'CLIENTE RETIRO',
                'serviceType': 'internet',
                'requestType': 'retiro',
                'planId': self.plan.id,
                'motivoId': self.motivo_retiro.id,
                'equipmentDelivered': True,
                'equipmentSerial': 'SERIE-ORIGINAL',
                'equipmentRecoveryRequired': False,
            }, content_type='application/json', **self._auth())
        self.assertEqual(response.status_code, 201, response.content)
        sale = Sale.objects.get(id=response.json()['id'])

        updated = self.client.put(
            f'/api/sales/{sale.id}', {
                'equipmentDelivered': True,
                'equipmentSerial': 'SERIE-NUEVA',
                'motivoId': self.motivo_retiro.id,
                'notes': 'SERIE CORREGIDA',
            }, content_type='application/json', **self._auth())
        self.assertEqual(updated.status_code, 200, updated.content)

        sale.refresh_from_db()
        self.assertEqual(sale.equipment_serial, 'SERIE-NUEVA')
        movements = InventarioMovimiento.objects.filter(sale=sale)
        self.assertEqual(movements.count(), 1)
        self.assertEqual(movements.get().serie, 'SERIE-NUEVA')

    def test_edicion_traslado_actualiza_la_misma_fila(self):
        response = self.client.post(
            '/api/sales', {
                'date': date.today().isoformat(),
                'clientCode': 'EDIT-TRA',
                'clientName': 'CLIENTE TRASLADO',
                'serviceType': 'internet',
                'requestType': 'traslado_externo',
                'planId': self.plan.id,
                'coverageZoneId': self.zone.id,
                'transferTariffId': self.tariff.id,
                'transferCurrentAddress': 'ORIGEN',
                'transferNewAddress': 'DESTINO ORIGINAL',
                'transferReferences': 'REFERENCIA',
                'transferHasSketch': True,
            }, content_type='application/json', **self._auth())
        self.assertEqual(response.status_code, 201, response.content)
        sale = Sale.objects.get(id=response.json()['id'])

        updated = self.client.put(
            f'/api/sales/{sale.id}', {
                'transferNewAddress': 'DESTINO EDITADO',
                'transferReferences': 'REFERENCIA EDITADA',
                'transferHasSketch': True,
                'notes': 'TRASLADO EDITADO',
            }, content_type='application/json', **self._auth())
        self.assertEqual(updated.status_code, 200, updated.content)

        self.assertEqual(TrasladoExterno.objects.filter(sale=sale).count(), 1)
        transfer = TrasladoExterno.objects.get(sale=sale)
        self.assertEqual(transfer.new_address, 'DESTINO EDITADO')
        self.assertEqual(transfer.references, 'REFERENCIA EDITADA')
        self.assertEqual(transfer.tariff_amount, self.tariff.amount)
        sale.refresh_from_db()
        self.assertEqual(sale.total, self.tariff.amount)

    def test_edicion_recontratacion_actualiza_condiciones(self):
        response = self.client.post(
            '/api/sales', {
                'date': date.today().isoformat(),
                'clientCode': 'EDIT-REC',
                'clientName': 'CLIENTE RECONTRATA',
                'serviceType': 'internet',
                'requestType': 'recontratacion',
                'planId': self.plan.id,
                'coverageZoneId': self.zone.id,
                'equipmentRetained': True,
                'requiresTechnicalVisit': False,
                'debtApplies': True,
                'debtAmount': '50.00',
            }, content_type='application/json', **self._auth())
        self.assertEqual(response.status_code, 201, response.content)
        sale = Sale.objects.get(id=response.json()['id'])

        updated = self.client.put(
            f'/api/sales/{sale.id}', {
                'equipmentRetained': False,
                'requiresTechnicalVisit': True,
                'debtApplies': False,
                'debtAmount': 0,
                'notes': 'CONDICIONES ACTUALIZADAS',
            }, content_type='application/json', **self._auth())
        self.assertEqual(updated.status_code, 200, updated.content)

        sale.refresh_from_db()
        self.assertFalse(sale.equipment_retained)
        self.assertTrue(sale.requires_technical_visit)
        self.assertFalse(sale.debt_applies)
        self.assertEqual(sale.debt_amount, Decimal('0'))
        self.assertEqual(
            sale.total, self.plan.monthly + self.plan.installation)

    def test_edicion_conserva_y_permite_cambiar_vendedor_externo(self):
        seller = self._user('edit_external_seller')
        function = TemporaryFunction.objects.get(code='external_seller')
        TemporaryAssignment.objects.create(
            user=seller,
            function=function,
            assigned_by=self.admin,
            starts_at=timezone.now() - timedelta(hours=1),
            ends_at=timezone.now() + timedelta(hours=1),
            status='active',
        )
        response = self.client.post(
            '/api/sales', {
                'date': date.today().isoformat(),
                'clientCode': 'EDIT-EXT',
                'clientName': 'CLIENTE EXTERNO',
                'serviceType': 'internet',
                'requestType': 'nuevo_contrato',
                'planId': self.plan.id,
                'coverageZoneId': self.zone.id,
                'canalCaptacionId': self.canal_facebook.id,
                'sellerUserId': seller.id,
            }, content_type='application/json', **self._auth())
        self.assertEqual(response.status_code, 201, response.content)
        sale = Sale.objects.get(id=response.json()['id'])
        self.assertEqual(sale.seller_user_id, seller.id)
        self.assertEqual(Contract.objects.get(sale=sale).seller_user_id, seller.id)

        detail = self.client.get(f'/api/sales/{sale.id}', **self._auth())
        self.assertEqual(detail.json()['sellerUserId'], seller.id)

        # Un PUT parcial no borra el vendedor asignado.
        partial = self.client.put(
            f'/api/sales/{sale.id}', {'notes': 'SIN TOCAR VENDEDOR'},
            content_type='application/json', **self._auth())
        self.assertEqual(partial.status_code, 200, partial.content)
        sale.refresh_from_db()
        self.assertEqual(sale.seller_user_id, seller.id)
        self.assertEqual(Contract.objects.get(sale=sale).seller_user_id, seller.id)

        cleared = self.client.put(
            f'/api/sales/{sale.id}',
            {'sellerUserId': None, 'notes': 'QUITAR VENDEDOR'},
            content_type='application/json', **self._auth())
        self.assertEqual(cleared.status_code, 200, cleared.content)
        sale.refresh_from_db()
        self.assertIsNone(sale.seller_user_id)
        contract = Contract.objects.get(sale=sale)
        self.assertIsNone(contract.seller_user_id)
        self.assertEqual(contract.external_seller, '')

    def test_version_obsoleta_no_sobrescribe(self):
        sale = self._create_contract()
        first = self.client.put(
            f'/api/sales/{sale.id}', {'notes': 'PRIMERA', 'version': sale.version},
            content_type='application/json', **self._auth())
        self.assertEqual(first.status_code, 200, first.content)

        stale = self.client.put(
            f'/api/sales/{sale.id}', {'notes': 'OBSOLETA', 'version': sale.version},
            content_type='application/json', **self._auth())
        self.assertEqual(stale.status_code, 409, stale.content)
        sale.refresh_from_db()
        self.assertEqual(sale.notes, 'PRIMERA')
