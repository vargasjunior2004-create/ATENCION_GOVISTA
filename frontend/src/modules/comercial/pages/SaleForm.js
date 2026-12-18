import React, { useState, useEffect, useRef } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import api from '../../../services/api';
import { Button, Input, Select, RadioChoiceGroup, Card, Alert, TotalDisplay } from '../../../components/ui';
import { Check, ExternalLink, MapPin, Route, Wrench, Package, ReceiptText, PencilLine, Sparkles } from 'lucide-react';
import { useAuth } from '../../../context/AuthContext';
import useRequestTypes from '../../../hooks/useRequestTypes';
import useMotivos from '../../../hooks/useMotivos';
import useCanalesCaptacion from '../../../hooks/useCanalesCaptacion';
import SalePreviewModal from '../../../components/SalePreview';
import { SERVICE_TYPES, SERVICE_TYPE_TO_PLAN_TYPE } from '../serviceTypes';

const SERVICE_TYPE_LABELS = Object.fromEntries(
  SERVICE_TYPES.map((t) => [t.value, t.label]));

// Tipo de servicio -> familia de plan que ese servicio puede contratar.
// El catalogo de planes distingue tres familias, no cinco servicios: por eso
// TV analoga y TV digital comparten 'tv', y los combos comparten 'combo'.

// Servicio anterior que se presume por defecto segun la familia del plan
// elegido. El operador puede corregirlo si el cliente tiene otra variante.
const FAMILY_DEFAULT_SERVICE = {
  internet: 'internet',
  tv: 'tv',
  combo: 'combo_analog',
};

const FAMILY_LABELS = { internet: 'INTERNET', tv: 'TV', combo: 'COMBO' };

const ADDITION_TYPES = [
  { value: 'adicion_internet', label: 'ADICION INTERNET' },
  { value: 'adicion_tv', label: 'ADICION TV' },
];

export default function SaleForm() {
  const { id: editSaleId } = useParams();
  const navigate = useNavigate();
  const isEdit = Boolean(editSaleId);
  const getToday = () => {
    const now = new Date();
    const bolivia = new Date(now.toLocaleString('en-US', { timeZone: 'America/La_Paz' }));
    const y = bolivia.getFullYear();
    const m = String(bolivia.getMonth() + 1).padStart(2, '0');
    const d = String(bolivia.getDate()).padStart(2, '0');
    return `${y}-${m}-${d}`;
  };
  const today = getToday();
  const [plans, setPlans] = useState([]);
  const [coverageZones, setCoverageZones] = useState([]);
  const [coverageZonesLoading, setCoverageZonesLoading] = useState(true);
  const [coverageZonesError, setCoverageZonesError] = useState('');
  const [form, setForm] = useState({
    date: today, customerId: '', clientCode: '', clientName: '', clientCi: '', clientPhone: '', serviceType: 'internet',
    requestType: '', additionType: '', planFromId: '',
    serviceTypeFrom: '', motivoId: '', notes: '',
    planId: '', coverageZoneId: '',
    canalCaptacionId: '',
    equipmentRetained: null, requiresTechnicalVisit: null,
     equipmentDelivered: null, equipmentSerial: '', equipmentRecoveryRequired: false,
    scheduledReturnDate: '',
    meterNumber: '', sellerUserId: '',
    debtApplies: false, debtAmount: '',
    transferCurrentAddress: '', transferNewAddress: '',
    transferReferences: '', transferHasSketch: null, transferTariffId: '',
  });
  const { tipos: requestTypes, modoOf, nombreOf } = useRequestTypes();
  const { user, hasPermission } = useAuth();
  const { porCategoria, nombreOf: motivoNombreOf } = useMotivos();
  const {
    canales: canalesCaptacion,
    loading: canalesCaptacionLoading,
    error: canalesCaptacionError,
    nombreOf: canalCaptacionNombreOf,
  } = useCanalesCaptacion();
  const modo = modoOf(form.requestType);
  const [selectedPlan, setSelectedPlan] = useState(null);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');
  const [loading, setLoading] = useState(false);
  const [showPreview, setShowPreview] = useState(false);
  const [scanFile, setScanFile] = useState(null);
  const [scanLoading, setScanLoading] = useState(false);
  const [scanError, setScanError] = useState('');
  const [scanNotice, setScanNotice] = useState('');
  const [retirementReady, setRetirementReady] = useState(false);
  const [entryMode, setEntryMode] = useState(null);
  const [scanPreviewUrl, setScanPreviewUrl] = useState('');
  const [coverageZoneOptions, setCoverageZoneOptions] = useState([]);
  const scanInputRef = useRef(null);

  const [query, setQuery] = useState('');
  const [customers, setCustomers] = useState([]);
  const [showDropdown, setShowDropdown] = useState(false);
  const [selectedCustomer, setSelectedCustomer] = useState(null);
  const [selectedSourceContract, setSelectedSourceContract] = useState(null);
  const dropdownRef = useRef(null);

  // Promotion state
  const [promotions, setPromotions] = useState([]);
  const [selectedPromotion, setSelectedPromotion] = useState(null);
  const [priceMode, setPriceMode] = useState('normal');
  const [transferTariffs, setTransferTariffs] = useState([]);
  const [externalSellers, setExternalSellers] = useState([]);
  const [equipmentLookup, setEquipmentLookup] = useState(null);
  const [equipmentLookupError, setEquipmentLookupError] = useState('');
  const [loadedSale, setLoadedSale] = useState(null);
  const [editLoading, setEditLoading] = useState(isEdit);
  const [editLoadError, setEditLoadError] = useState('');

  useEffect(() => {
    if (!scanFile || !scanFile.type.startsWith('image/')) {
      setScanPreviewUrl('');
      return undefined;
    }
    const url = URL.createObjectURL(scanFile);
    setScanPreviewUrl(url);
    return () => URL.revokeObjectURL(url);
  }, [scanFile]);

  useEffect(() => {
    api.getActivePlans().then(setPlans).catch(() => {});
    api.getActiveTransferTariffs().then(setTransferTariffs).catch(() => {});
    api.getActiveExternalSellers()
      .then(setExternalSellers)
      .catch((err) => setError(
        err.error || 'No se pudieron cargar los vendedores externos activos.',
      ));
  }, []);

  useEffect(() => {
    let active = true;
    api.getActiveCoverageZones()
      .then((zones) => {
        if (active) setCoverageZones(zones);
      })
      .catch((err) => {
        if (active) {
          setCoverageZonesError(
            err?.error || 'No se pudieron cargar las zonas de cobertura.',
          );
        }
      })
      .finally(() => {
        if (active) setCoverageZonesLoading(false);
      });
    return () => { active = false; };
  }, []);

  // El usuario elige el tipo antes de entrar al formulario correspondiente.
  // Si el tipo seleccionado deja de estar disponible, se corrige al primero.
  useEffect(() => {
    if (!requestTypes.length) return;
    if (!form.requestType) return;
    if (requestTypes.some((t) => t.code === form.requestType)) return;
    setForm((f) => ({ ...f, requestType: requestTypes[0].code }));
  }, [requestTypes, form.requestType]);

  // Modo edición: carga la solicitud completa y precarga exactamente los
  // mismos campos que usa el formulario de registro.
  useEffect(() => {
    if (!isEdit) return undefined;
    if (!hasPermission('comercial.change')) {
      setEditLoadError('No tienes permisos para editar solicitudes.');
      setEditLoading(false);
      return undefined;
    }
    let active = true;
    setEditLoading(true);
    setEditLoadError('');
    api.getSale(editSaleId)
      .then((sale) => {
        if (!active) return;
        setLoadedSale(sale);
        setForm({
          date: sale.date,
          customerId: sale.customerId || '',
          clientCode: sale.clientCode || '',
          clientName: sale.clientName || '',
          clientCi: sale.clientCi || '',
          clientPhone: sale.clientPhone || '',
          serviceType: sale.serviceType,
          requestType: sale.requestType,
          additionType: sale.additionType || '',
          planFromId: sale.previousPlan?.id ? String(sale.previousPlan.id) : '',
          serviceTypeFrom: sale.serviceTypeFrom || '',
          motivoId: sale.motivo ? String(sale.motivo) : '',
          notes: sale.notes || '',
          planId: sale.planId ? String(sale.planId) : '',
          coverageZoneId: sale.coverageZoneId ? String(sale.coverageZoneId) : '',
          canalCaptacionId: sale.canalCaptacionId ? String(sale.canalCaptacionId) : '',
          equipmentRetained: sale.equipmentRetained ?? null,
          requiresTechnicalVisit: sale.requiresTechnicalVisit ?? null,
          equipmentDelivered: sale.equipmentDelivered ?? null,
          equipmentSerial: sale.equipmentSerial || '',
          equipmentRecoveryRequired: Boolean(sale.equipmentRecoveryRequired),
          scheduledReturnDate: sale.scheduledReturnDate || '',
          meterNumber: sale.meterNumber || '',
          sellerUserId: sale.sellerUserId ? String(sale.sellerUserId) : '',
          debtApplies: Boolean(sale.debtApplies),
          debtAmount: sale.debtAmount ?? '',
          transferCurrentAddress: sale.traslado?.currentAddress || '',
          transferNewAddress: sale.traslado?.newAddress || '',
          transferReferences: sale.traslado?.references || '',
          transferHasSketch: sale.traslado?.hasPhysicalSketch ?? null,
          transferTariffId: sale.transferTariffId
            ? String(sale.transferTariffId) : '',
        });
        setSelectedCustomer(sale.customerId ? {
          id: sale.customerId,
          code: sale.clientCode,
          name: sale.clientName,
          ci: sale.clientCi,
          phone: sale.clientPhone,
          services: [],
        } : null);
        setQuery(sale.clientName || '');
        setRetirementReady(true);
      })
      .catch((err) => {
        if (active) {
          setEditLoadError(
            err?.error || 'No se pudo cargar la solicitud para editar.',
          );
        }
      })
      .finally(() => {
        if (active) setEditLoading(false);
      });
    return () => { active = false; };
  }, [isEdit, editSaleId]);

  const searchCustomers = async (q) => {
    setQuery(q.toUpperCase());
    if (!q.trim()) { setCustomers([]); return; }
    try {
      const res = await api.searchCustomers(q);
      setCustomers(res);
      setShowDropdown(true);
    } catch (err) { setCustomers([]); }
  };

  const pickCustomer = (c) => {
    setSelectedCustomer(c);
    setSelectedSourceContract(null);
    setForm((prev) => ({
      ...prev,
      customerId: c.id,
      clientCode: c.code,
      clientName: c.name,
      clientCi: c.ci || '',
      clientPhone: c.phone || '',
    }));
    setQuery(c.name);
    setCustomers([]);
    setShowDropdown(false);
  };

  useEffect(() => {
    const onClick = (e) => {
      if (dropdownRef.current && !dropdownRef.current.contains(e.target)) setShowDropdown(false);
    };
    document.addEventListener('click', onClick);
    return () => document.removeEventListener('click', onClick);
  }, []);

  const isRetiro = modo === 'retiro';
  const isBajaTemporal = modo === 'baja_temporal';
  const isRetiroLike = isRetiro || isBajaTemporal;
  const isCambio = modo === 'cambio_plan';
  const isAdicion = modo === 'adicion';
  const isRecontratacion = form.requestType === 'recontratacion';
  const isNewContract = form.requestType === 'nuevo_contrato';
  const isContract = modo === 'nuevo' || isRecontratacion;
  const isTransfer = form.requestType === 'traslado_externo';
  const hasTransferTariff = Boolean(form.transferTariffId)
    || transferTariffs.some(
      (item) => item.service_type === SERVICE_TYPE_TO_PLAN_TYPE[form.serviceType],
    );
  const requiresCoverageZone = isContract || isTransfer;
  const storedCoverageZone = isEdit && loadedSale?.coverageZone
    && !coverageZones.some(
      (zone) => String(zone.id) === String(loadedSale.coverageZone.id))
    ? { ...loadedSale.coverageZone, isActive: loadedSale.coverageZone.is_active }
    : null;
  const coverageZoneOptionsForForm = storedCoverageZone
    ? [...coverageZones, storedCoverageZone]
    : coverageZones;
  const coverageZoneSelectionError = coverageZonesError || (
    !coverageZonesLoading && coverageZoneOptionsForForm.length === 0
      ? 'No hay zonas activas disponibles. Contacte al administrador.'
      : ''
  );
  const storedCanalCaptacion = isEdit && loadedSale?.canalCaptacion
    && !canalesCaptacion.some(
      (canal) => String(canal.id) === String(loadedSale.canalCaptacion.id))
    ? loadedSale.canalCaptacion
    : null;
  const canalCaptacionOptions = storedCanalCaptacion
    ? [...canalesCaptacion, storedCanalCaptacion]
    : canalesCaptacion;
  const storedSeller = isEdit && loadedSale?.sellerUserId
    && !externalSellers.some(
      (seller) => String(seller.id) === String(loadedSale.sellerUserId))
    ? { id: loadedSale.sellerUserId, name: loadedSale.sellerName }
    : null;
  const externalSellerOptions = storedSeller
    ? [...externalSellers, storedSeller]
    : externalSellers;
  const selectedCoverageZone = coverageZoneOptionsForForm.find(
    (zone) => String(zone.id) === String(form.coverageZoneId),
  );
  const isCallCenter = (user?.roles || []).some(
    (role) => role.code === 'call-center',
  );
  const contractOrigin = form.sellerUserId
    ? 'externo'
    : isCallCenter ? 'virtual' : 'oficina';
  const contractOriginLabel = {
    oficina: 'OFICINA',
    virtual: 'VIRTUAL',
    externo: 'EXTERNO',
  }[contractOrigin];

  // Motivos del catalogo segun el formulario que corresponde.
  const motivosCambio = porCategoria('cambio');
  const motivosRetiro = porCategoria('retiro');

  // El plan nuevo se filtra por el servicio NUEVO. El plan anterior se
  // filtra por su propia familia, no por el servicio nuevo: por eso ahora
  // es posible cambiar de Combo a Internet o de TV a Combo, que antes era
  // imposible porque ambos selectores compartian un unico tipo de servicio.
  const newPlanOptions = plans.filter((p) => {
    if (modo === 'adicion') return p.type === 'combo';
    // En baja temporal se permiten todos los planes (incluidos legacy),
    // porque el cliente puede tener cualquier plan registrado.
    if (isBajaTemporal) return true;
    return p.type === SERVICE_TYPE_TO_PLAN_TYPE[form.serviceType];
  });

  const additionCurrentOptions = SERVICE_TYPES.filter((t) => (
    SERVICE_TYPE_TO_PLAN_TYPE[t.value] === 'internet'
    || SERVICE_TYPE_TO_PLAN_TYPE[t.value] === 'tv'
  ));

  // El plan anterior se ofrece completo y agrupado por familia, sin atarse
  // al servicio nuevo. Se omite el plan ya elegido como nuevo para no
  // proponer un cambio que no cambia nada.
  const previousPlanOptions = isCambio
    ? plans.filter((p) => String(p.id) !== String(form.planId))
    : [];

  const currentPlans = newPlanOptions.filter((p) => !p.legacy);
  // Los planes anteriores siguen siendo seleccionables para retiros,
  // bajas temporales y traslados: conservan el plan histórico del cliente.
  const legacyPlans = (isRetiroLike || isTransfer)
    ? newPlanOptions.filter((p) => p.legacy) : [];

  const selectedPreviousPlan = plans.find(
    (p) => String(p.id) === String(form.planFromId)) || null;

  const previousFamily = selectedPreviousPlan ? selectedPreviousPlan.type : null;
  const currentFamily = SERVICE_TYPE_TO_PLAN_TYPE[form.serviceType];
  const isServiceChange = isCambio && previousFamily && currentFamily
    && previousFamily !== currentFamily;

  // El backend vuelve a validar todo esto; aqui solo se evita que el
  // operador vea un formulario que el servidor va a rechazar.
  const samePlanSelected = isCambio && form.planFromId
    && String(form.planId) === String(form.planFromId)
    && (!form.serviceTypeFrom || form.serviceTypeFrom === form.serviceType);

  const canPrefillFromContract = isCambio || isAdicion || isTransfer;
  const usableSourceContracts = (selectedCustomer?.services || []).filter(
    (contract) => !['retirado', 'inactivo'].includes(contract.status),
  );

  const applySourceContract = (contract) => {
    if (!contract || !canPrefillFromContract) return;
    setSelectedSourceContract(contract);
    setForm((prev) => {
      const next = { ...prev };
      if (isCambio) {
        next.planFromId = String(contract.plan_id || '');
        next.serviceTypeFrom = contract.service_type || '';
      }
      if (isAdicion) {
        const serviceIsValid = additionCurrentOptions.some(
          (service) => service.value === contract.service_type,
        );
        next.serviceTypeFrom = serviceIsValid ? contract.service_type : '';
      }
      if (isTransfer) {
        next.serviceType = contract.service_type || prev.serviceType;
        next.planId = String(contract.plan_id || '');
        next.meterNumber = contract.meter_number || '';
      }
      return next;
    });
  };

  useEffect(() => {
    if (!canPrefillFromContract) {
      setSelectedSourceContract(null);
      return;
    }
    if (!usableSourceContracts.length) {
      setSelectedSourceContract(null);
      return;
    }
    const current = usableSourceContracts.find(
      (contract) => contract.id === selectedSourceContract?.id,
    );
    if (current) {
      applySourceContract(current);
      return;
    }
    if (usableSourceContracts.length === 1) {
      applySourceContract(usableSourceContracts[0]);
    } else {
      setSelectedSourceContract(null);
    }
  }, [selectedCustomer, form.requestType]);

  useEffect(() => {
    if (form.planId) {
      const p = plans.find((pl) => String(pl.id) === String(form.planId));
      setSelectedPlan(p || null);
      // Fetch active promotions for this plan
      api.getActivePromotions(form.planId)
        .then(setPromotions)
        .catch(() => setPromotions([]));
      setPriceMode('normal');
      setSelectedPromotion(null);
    } else {
      setSelectedPlan(null);
      setPromotions([]);
      setSelectedPromotion(null);
      setPriceMode('normal');
    }
  }, [form.planId, plans]);

  // Al editar se vuelve a mostrar la promoción guardada, aunque ya no esté
  // vigente. Si el usuario elige precio normal, se envía null para quitarla.
  useEffect(() => {
    if (!isEdit || !loadedSale?.promotionDetail) return;
    if (String(form.planId) !== String(loadedSale.planId)) return;
    const detail = loadedSale.promotionDetail;
    const activePromotion = promotions.find(
      (promo) => String(promo.id) === String(detail.id),
    );
    setSelectedPromotion(activePromotion || { ...detail });
    setPriceMode('promo');
  }, [isEdit, loadedSale, promotions, form.planId]);

  const handlePriceModeChange = (mode, promo) => {
    setPriceMode(mode);
    setSelectedPromotion(mode === 'promo' ? promo : null);
  };

  const getEffectivePrices = () => {
    if (isTransfer) {
      const family = SERVICE_TYPE_TO_PLAN_TYPE[form.serviceType];
      const tariff = transferTariffs.find((item) => item.service_type === family);
      // Si la tarifa guardada ya está inactiva, el detalle cargado conserva
      // el importe pactado original para mostrarlo en la vista previa.
      const storedAmount = isEdit
        && loadedSale?.traslado
        && String(form.transferTariffId) === String(loadedSale.transferTariffId)
        ? loadedSale.traslado.tariffAmount
        : null;
      return {
        installation: 0,
        monthly: 0,
        total: Number(storedAmount ?? tariff?.amount ?? 0),
      };
    }
    if (!selectedPlan) return { installation: 0, monthly: 0, total: 0 };
    const installation = parseFloat(selectedPlan.installation) || 0;
    const monthly = parseFloat(selectedPlan.monthly) || 0;
    if (priceMode === 'promo' && selectedPromotion) {
      const promoInst = selectedPromotion.apply_installation
        ? parseFloat(selectedPromotion.installation_price)
        : installation;
      const promoMonthly = selectedPromotion.apply_monthly
        ? parseFloat(selectedPromotion.monthly_price)
        : monthly;
      return {
        installation: (isAdicion || isCambio) ? 0 : promoInst,
        monthly: promoMonthly,
        total: isRetiroLike || isAdicion || isCambio ? promoMonthly : promoMonthly + promoInst,
      };
    }
    return {
      installation: (isAdicion || isCambio) ? 0 : installation,
      monthly,
      total: isRetiroLike || isAdicion || isCambio ? monthly : installation + monthly,
    };
  };

  const effectivePrices = getEffectivePrices();
  const debtValue = isRecontratacion && form.debtApplies
    ? Number(form.debtAmount || 0) : 0;
  const totalWithDebt = effectivePrices.total + debtValue;

  const handleChange = (e) => {
    const { name, value } = e.target;
    const UPPERCASE_FIELDS = ['clientCode', 'clientName', 'notes'];
    const finalValue = UPPERCASE_FIELDS.includes(name) ? value.toUpperCase() : value;
    if (['clientCode', 'clientName', 'clientCi', 'clientPhone'].includes(name)) {
      setSelectedCustomer(null);
    }
    setForm((prev) => {
      const next = { ...prev, [name]: finalValue };
      // Cambiar el servicio nuevo invalida el plan nuevo, y con el el tipo
      // de servicio anterior derivado: dejarlos puestos dejaria un plan
      // incompatible seleccionado que el backend rechazaria.
      if (name === 'serviceType') {
        if (modoOf(prev.requestType) === 'baja_temporal') {
          // En baja temporal todos los planes están disponibles; no se limpia
          // el plan salvo incompatibilidad real.
          const picked = plans.find((p) => String(p.id) === String(prev.planId));
          if (picked && picked.type !== SERVICE_TYPE_TO_PLAN_TYPE[finalValue]) {
            next.planId = '';
          }
        } else {
          next.planId = '';
          next.serviceTypeFrom = '';
          next.transferTariffId = '';
        }
      }
      // En baja temporal se muestran todos los planes; al elegir uno, se
      // alinea el tipo de servicio con la familia del plan para cumplir la
      // validación del backend.
      if (name === 'planId' && modoOf(prev.requestType) === 'baja_temporal') {
        const picked = plans.find((p) => String(p.id) === String(finalValue));
        if (picked) {
          const familyToService = { internet: 'internet', tv: 'tv', combo: 'combo_analog' };
          next.serviceType = familyToService[picked.type] || prev.serviceType;
        }
      }
        if (name === 'requestType') {
          next.planId = '';
          next.motivoId = '';
          next.coverageZoneId = '';
          const nuevoModo = modoOf(value);
          if (nuevoModo === 'adicion') next.serviceType = 'combo_analog';
          if (value !== 'nuevo_contrato') next.canalCaptacionId = '';
          if (nuevoModo !== 'adicion') next.additionType = '';
          if (nuevoModo !== 'adicion' && nuevoModo !== 'cambio_plan') {
            next.planFromId = '';
            next.serviceTypeFrom = '';
          }
          if (nuevoModo === 'adicion') {
            next.planFromId = '';
            next.serviceTypeFrom = '';
          }
        if (value !== 'recontratacion') {
          next.equipmentRetained = null;
          next.requiresTechnicalVisit = null;
          next.debtApplies = false;
          next.debtAmount = '';
        }
        if (nuevoModo !== 'retiro' && nuevoModo !== 'baja_temporal') {
          next.equipmentDelivered = null;
          next.equipmentSerial = '';
          next.equipmentRecoveryRequired = false;
          setEquipmentLookup(null);
          setEquipmentLookupError('');
        }
        if (nuevoModo !== 'baja_temporal') {
          next.scheduledReturnDate = '';
        }
        if (value !== 'traslado_externo') {
          next.transferCurrentAddress = '';
          next.transferNewAddress = '';
          next.transferReferences = '';
          next.transferHasSketch = null;
          next.transferTariffId = '';
        }
        if (
          !isEdit
          && (
            nuevoModo === 'retiro'
            || nuevoModo === 'baja_temporal'
            || nuevoModo === 'nuevo'
            || modoOf(form.requestType) === 'retiro'
            || modoOf(form.requestType) === 'baja_temporal'
            || form.requestType === 'nuevo_contrato'
          )
        ) {
          setRetirementReady(false);
          setScanFile(null);
          setScanError('');
          setScanNotice('');
          if (scanInputRef.current) scanInputRef.current.value = '';
        }
      }
      return next;
    });
  };

  const handlePreviousPlanChange = (e) => {
    const value = e.target.value;
    const picked = plans.find((p) => String(p.id) === String(value));
    setForm((prev) => ({
      ...prev,
      planFromId: value,
      // El servicio anterior se deduce del plan anterior. El operador solo
      // tiene que corregirlo cuando el cliente tiene otra variante (analogica
      // o digital) de la misma familia.
      serviceTypeFrom: picked ? (FAMILY_DEFAULT_SERVICE[picked.type] || '') : '',
    }));
  };

  const lookupEquipment = async (value) => {
    const serial = value.trim();
    setEquipmentLookup(null);
    setEquipmentLookupError('');
    if (!serial) return;
    try {
      setEquipmentLookup(await api.getEquipmentBySerial(serial));
    } catch (err) {
      setEquipmentLookupError(err?.error || 'Serie no encontrada en inventario.');
    }
  };

  const acceptScanFile = (file) => {
    if (!file) return;
    const extension = `.${file.name.split('.').pop().toLowerCase()}`;
    const validType = ['application/pdf', 'image/jpeg', 'image/png', 'image/webp'].includes(file.type)
      || ['.pdf', '.jpg', '.jpeg', '.png', '.webp'].includes(extension);
    if (!validType) {
      setScanFile(null);
      setScanError('Formato no permitido. Usa PDF, JPG, JPEG, PNG o WEBP.');
      setRetirementReady(true);
      return;
    }
    if (file.size > 10 * 1024 * 1024) {
      setScanFile(null);
      setScanError('El archivo supera el máximo permitido de 10 MB.');
      setRetirementReady(true);
      return;
    }
    setScanFile(file);
    setScanError('');
    setScanNotice('');
    setRetirementReady(false);
  };

  const handleDocumentPaste = (event) => {
    if (entryMode !== 'ai' || (!isRetiroLike && !isNewContract) || event.defaultPrevented) return;
    if (event.defaultPrevented) return;
    const imageItem = [...(event.clipboardData?.items || [])]
      .find((item) => item.kind === 'file' && item.type.startsWith('image/'));
    const file = imageItem?.getAsFile();
    if (file) {
      event.preventDefault();
      acceptScanFile(new File([file], `captura-venta-${Date.now()}.png`, {
        type: file.type || 'image/png',
      }));
    }
  };

  const scanSaleDocument = async () => {
    if (!scanFile) return;
    const controller = new AbortController();
    const timeoutId = setTimeout(() => controller.abort(), 30000);
    setScanLoading(true);
    setScanError('');
    setScanNotice('');
    try {
      const result = await api.scanSaleDocument(
        scanFile,
        isNewContract ? 'installation' : 'retirement',
        { signal: controller.signal },
      );
      const extracted = result.fields || {};
      setForm((prev) => ({
        ...prev,
        ...Object.fromEntries(
          ['clientCode', 'clientName', 'clientCi', 'clientPhone',
            'serviceType', 'notes', 'meterNumber', 'equipmentSerial']
            .filter((key) => extracted[key])
            .map((key) => [key, extracted[key]]),
        ),
        planId: extracted.planId ? String(extracted.planId) : prev.planId,
        planFromId: extracted.planFromId ? String(extracted.planFromId) : prev.planFromId,
        coverageZoneId: extracted.coverageZoneId
          ? String(extracted.coverageZoneId) : prev.coverageZoneId,
      }));
      if (extracted.clientName) setQuery(extracted.clientName);
      const warnings = result.warnings || [];
      if (result.plan_options?.length > 1) {
        warnings.push('Hay varias coincidencias de plan. Selecciona el plan manualmente.');
      }
      setCoverageZoneOptions(result.coverage_zone_options || []);
      if (isNewContract && result.coverage_zone_options?.length > 1) {
        warnings.push('Hay varias coincidencias de zona. Selecciona la zona manualmente.');
      } else if (
        isNewContract
        && result.coverage_zone_options?.length === 0
        && !result.fields?.coverageZoneId
      ) {
        warnings.push('No se pudo relacionar automáticamente la dirección con una zona.');
      }
      setRetirementReady(true);
      setScanNotice(warnings.length
        ? `Lectura terminada. ${warnings.join(' ')} Revisa y completa los campos faltantes.`
        : 'Lectura terminada. Revisa los datos antes de guardar.');
    } catch (err) {
      setRetirementReady(true);
      setScanNotice(
        err?.name === 'AbortError'
          ? 'La lectura tardó demasiado. Puedes completar el formulario manualmente.'
          : `${err?.error || 'No fue posible extraer los datos del documento.'} Puedes completar el formulario manualmente.`,
      );
    } finally {
      clearTimeout(timeoutId);
      setScanLoading(false);
    }
  };

  const handleScanDrop = (event) => {
    event.preventDefault();
    acceptScanFile(event.dataTransfer.files?.[0]);
  };

  const clearScannedDocument = () => {
    setScanFile(null);
    setScanError('');
    setScanNotice('');
    setCoverageZoneOptions([]);
    setRetirementReady(false);
    if (scanInputRef.current) scanInputRef.current.value = '';
    setForm((prev) => ({
      ...prev,
      clientCode: '', clientName: '', clientCi: '', clientPhone: '',
      serviceType: 'internet', planId: '', planFromId: '', serviceTypeFrom: '',
      motivoId: '', additionType: '', equipmentDelivered: null,
      equipmentSerial: '', equipmentRecoveryRequired: false,
      notes: '', meterNumber: '', coverageZoneId: '', canalCaptacionId: '',
      transferCurrentAddress: '', transferNewAddress: '', transferReferences: '',
      transferHasSketch: null,
    }));
    setQuery('');
    setSelectedCustomer(null);
    setEquipmentLookup(null);
    setEquipmentLookupError('');
    setShowPreview(false);
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    setSuccess('');
    const canalRequired = isNewContract && !form.canalCaptacionId
      && (!isEdit || loadedSale?.requestType !== 'nuevo_contrato');
    if (canalRequired) {
      setError('Selecciona de dónde nos conociste para registrar el nuevo contrato.');
      return;
    }
    setLoading(true);
    try {
      const sellerChanged = !isEdit
        || String(form.sellerUserId || '')
          !== String(loadedSale?.sellerUserId || '');
      const samePlanAsLoaded = Boolean(isEdit && loadedSale)
        && String(form.planId) === String(loadedSale.planId);
      const loadedPromotionId = loadedSale?.promotion ?? null;
      const promotionId = selectedPromotion?.id ?? null;
      const samePromotion = String(promotionId || '')
        === String(loadedPromotionId || '');
      const promotionIsActive = promotionId != null && promotions.some(
        (promo) => String(promo.id) === String(promotionId),
      );

      const payload = {
        date: form.date,
        customerId: selectedCustomer?.id || null,
        clientCode: form.clientCode,
        clientName: form.clientName,
        serviceType: form.serviceType,
        requestType: form.requestType,
        additionType: isAdicion ? form.additionType : '',
        planFromId: isCambio && form.planFromId ? Number(form.planFromId) : null,
        serviceTypeFrom: (isCambio || isAdicion) && form.serviceTypeFrom
          ? form.serviceTypeFrom : null,
        motivoId: (isCambio || isRetiroLike) && form.motivoId ? Number(form.motivoId) : null,
        notes: form.notes,
        planId: Number(form.planId),
      };
      if (requiresCoverageZone) {
        payload.coverageZoneId = Number(form.coverageZoneId);
      }
      if (isContract) {
        payload.clientCi = form.clientCi;
        payload.clientPhone = form.clientPhone;
        payload.meterNumber = form.meterNumber;
        if (isNewContract && form.canalCaptacionId) {
          payload.canalCaptacionId = Number(form.canalCaptacionId);
        }
        // En edición solo se envía el vendedor si realmente cambió; así un
        // vendedor histórico inactivo no bloquea la edición y se conserva.
        if (!isEdit || sellerChanged) {
          payload.sellerUserId = form.sellerUserId
            ? Number(form.sellerUserId) : null;
        }
      }
      if (isRecontratacion) {
        payload.equipmentRetained = form.equipmentRetained;
        payload.requiresTechnicalVisit = form.requiresTechnicalVisit;
        payload.debtApplies = form.debtApplies;
        payload.debtAmount = form.debtApplies ? Number(form.debtAmount) : 0;
      }
      if (isRetiroLike) {
        payload.equipmentDelivered = form.equipmentDelivered;
        payload.equipmentSerial = form.equipmentDelivered ? form.equipmentSerial : '';
        payload.equipmentRecoveryRequired = form.equipmentRecoveryRequired;
      }
      if (isBajaTemporal) {
        payload.scheduledReturnDate = form.scheduledReturnDate;
      }
      if (isTransfer) {
        const family = SERVICE_TYPE_TO_PLAN_TYPE[form.serviceType];
        const tariff = transferTariffs.find((item) => item.service_type === family);
        payload.transferTariffId = form.transferTariffId
          ? Number(form.transferTariffId) : tariff?.id;
        payload.transferCurrentAddress = form.transferCurrentAddress;
        payload.transferNewAddress = form.transferNewAddress;
        payload.transferReferences = form.transferReferences;
        payload.transferHasSketch = form.transferHasSketch;
      }
      // Se conservan los importes aplicados cuando la edición no cambia el
      // plan ni la promoción; si cambian, el servidor vuelve a calcularlos.
      if (isEdit && samePlanAsLoaded && samePromotion
          && loadedSale.applied_installation != null
          && loadedSale.applied_monthly != null) {
        payload.appliedInstallation = loadedSale.applied_installation;
        payload.appliedMonthly = loadedSale.applied_monthly;
      }
      if (isEdit) {
        if (promotionIsActive) {
          payload.promotionId = Number(promotionId);
        } else if (promotionId == null && loadedPromotionId != null) {
          // El usuario quitó una promoción existente.
          payload.promotionId = null;
        }
        payload.version = loadedSale.version;
        await api.updateSale(editSaleId, payload);
        navigate('/comercial/solicitudes', { replace: true });
        return;
      }
      if (promotionIsActive) {
        payload.promotionId = Number(promotionId);
      }
      await api.createSale(payload);
      setSuccess('Registro guardado correctamente');
        setForm({ date: today, customerId: '', clientCode: '', clientName: '', clientCi: '', clientPhone: '', serviceType: 'internet', requestType: form.requestType, additionType: '', planFromId: '', serviceTypeFrom: '', motivoId: '', notes: '', planId: '', coverageZoneId: '', canalCaptacionId: '', equipmentRetained: null, requiresTechnicalVisit: null, equipmentDelivered: null, equipmentSerial: '', equipmentRecoveryRequired: false, scheduledReturnDate: '', meterNumber: '', sellerUserId: '', debtApplies: false, debtAmount: '', transferCurrentAddress: '', transferNewAddress: '', transferReferences: '', transferHasSketch: null, transferTariffId: '' });
       setEquipmentLookup(null); setEquipmentLookupError('');
      setSelectedPlan(null); setSelectedCustomer(null); setQuery(''); setCustomers([]);
      setPromotions([]); setSelectedPromotion(null); setPriceMode('normal');
      setShowPreview(false);
    } catch (err) {
      setError(err.error || (isEdit ? 'Error al actualizar' : 'Error al registrar'));
    } finally {
      setLoading(false);
    }
  };

  const formatDate = (dateStr) => {
    if (!dateStr) return '—';
    const [y, m, d] = dateStr.split('-');
    return `${d}/${m}/${y}`;
  };

  const getRequestLabel = (val) => {
    if (modoOf(val) === 'adicion' && form.additionType) {
      return form.additionType === 'adicion_internet' ? 'ADICION INTERNET' : 'ADICION TV';
    }
    return nombreOf(val);
  };

  const getServiceLabel = (val) => {
    const found = SERVICE_TYPES.find(t => t.value === val);
    return found ? found.label : val;
  };

  const getMotivoLabel = () => motivoNombreOf(form.motivoId);
  const coverageZoneSelect = (
    <div className="space-y-2">
      <Select
        label="Zona de cobertura / Barrio *"
        name="coverageZoneId"
        value={form.coverageZoneId}
        onChange={handleChange}
        required
        error={coverageZoneSelectionError}
      >
        <option value="">
          {coverageZonesLoading ? 'Cargando zonas...' : 'Seleccione una zona'}
        </option>
        {coverageZoneOptionsForForm.map((zone) => (
          <option key={zone.id} value={zone.id}>
            {zone.name}{zone.is_active === false ? ' (inactiva)' : ''}
          </option>
        ))}
      </Select>
      {selectedCoverageZone?.google_maps_url && (
        <a
          href={selectedCoverageZone.google_maps_url}
          target="_blank"
          rel="noopener noreferrer"
          className="inline-flex items-center gap-1 text-xs font-semibold text-brand-700 underline-offset-2 hover:underline focus:outline-none focus:ring-2 focus:ring-brand-500/40"
        >
          Ver cobertura en el mapa
          <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
        </a>
      )}
      {coverageZoneOptions.length > 1 && (
        <p className="text-xs font-semibold text-amber-700">
          Revisa las coincidencias sugeridas por la orden antes de guardar.
        </p>
      )}
    </div>
  );

  const previewSale = {
    date: formatDate(form.date),
    requestType: form.requestType,
    clientCode: form.clientCode,
    clientName: form.clientName,
    requestLabel: getRequestLabel(form.requestType),
    serviceLabel: getServiceLabel(form.serviceType),
    previousServiceLabel: SERVICE_TYPE_LABELS[form.serviceTypeFrom] || FAMILY_LABELS[previousFamily],
    previousPlanLabel: selectedPreviousPlan?.label,
    planLabel: selectedPlan?.label,
    promotionName: selectedPromotion?.name,
    installation: effectivePrices.installation.toFixed(2),
    monthly: effectivePrices.monthly.toFixed(2),
    total: totalWithDebt.toFixed(2),
    debtAmount: isRecontratacion ? Number(form.debtAmount || 0).toFixed(2) : null,
    totalToCollect: isRecontratacion
      ? totalWithDebt.toFixed(2)
      : null,
    equipmentRetained: isRecontratacion ? form.equipmentRetained : null,
    requiresTechnicalVisit: isRecontratacion ? form.requiresTechnicalVisit : null,
    transferCurrentAddress: isTransfer ? form.transferCurrentAddress : null,
    transferNewAddress: isTransfer ? form.transferNewAddress : null,
    transferZone: isTransfer ? selectedCoverageZone?.name : null,
    coverageZoneName: requiresCoverageZone ? selectedCoverageZone?.name : null,
    canalCaptacionNombre: isNewContract
      ? canalCaptacionNombreOf(Number(form.canalCaptacionId)) : null,
    transferReferences: isTransfer ? form.transferReferences : null,
    transferHasSketch: isTransfer ? form.transferHasSketch : null,
    motivo: getMotivoLabel(),
    equipmentDelivered: isRetiroLike ? form.equipmentDelivered : null,
    equipmentSerial: isRetiroLike && form.equipmentDelivered ? form.equipmentSerial : '',
    equipmentRecoveryRequired: isRetiroLike && form.equipmentRecoveryRequired,
    scheduledReturnDate: isBajaTemporal ? form.scheduledReturnDate : null,
    notes: form.notes,
  };

  const requestTypeSelector = (
    <Select
      label="Tipo de Solicitud *"
      name="requestType"
      value={form.requestType}
      onChange={handleChange}
      required
    >
      <option value="">Seleccione una solicitud...</option>
      {requestTypes.map((t) => (
        <option key={t.code} value={t.code}>{t.nombre}</option>
      ))}
    </Select>
  );

  const retirementUploadPanel = (
    <div
      className="rounded-2xl border-2 border-dashed border-brand-200 bg-brand-50/40 p-5 sm:p-8"
      onPaste={handleDocumentPaste}
      onDragOver={(event) => event.preventDefault()}
      onDrop={handleScanDrop}
    >
      <div className="mx-auto max-w-2xl text-center">
        <p className="text-lg font-black text-slate-900">
          {isNewContract ? 'Carga la orden de instalación' : 'Carga la orden de retiro'}
        </p>
        <p className="mt-2 text-sm text-slate-500">
          {isNewContract
            ? 'Usa la orden cuyo encabezado indique una instalación.'
            : 'Usa la orden cuyo encabezado diga “Retiro de aparato”.'}
          {' '}Selecciona una fotografía o PDF, arrástralo aquí o pega una captura con Ctrl+V.
        </p>
        <div className="mt-6 flex flex-col items-center gap-3">
          <input
            ref={scanInputRef}
            type="file"
            accept=".pdf,.jpg,.jpeg,.png,.webp,application/pdf,image/*"
            onChange={(event) => acceptScanFile(event.target.files?.[0])}
            className="block w-full max-w-md text-sm text-slate-500 file:mr-3 file:rounded-lg file:border-0 file:bg-white file:px-4 file:py-3 file:text-sm file:font-bold file:text-brand-700"
          />
          {scanFile && (
            <div className="w-full max-w-md rounded-xl border border-brand-200 bg-white p-3 text-left">
              <p className="truncate text-sm font-bold text-slate-800">{scanFile.name}</p>
              {scanPreviewUrl && (
                <img src={scanPreviewUrl} alt="Vista previa de la orden" className="mt-3 max-h-64 w-full rounded-lg object-contain" />
              )}
              <button type="button" onClick={clearScannedDocument} className="mt-3 text-sm font-bold text-red-600 hover:underline">
                Quitar archivo
              </button>
            </div>
          )}
          <Button type="button" onClick={scanSaleDocument} disabled={!scanFile || scanLoading}>
            {scanLoading ? 'Gemini está analizando el documento...' : 'Leer documento y completar formulario'}
          </Button>
        </div>
        {scanError && <p className="mt-4 text-sm font-semibold text-red-600">{scanError}</p>}
        {scanNotice && <p className="mt-4 text-sm font-semibold text-emerald-700">{scanNotice}</p>}
      </div>
    </div>
  );

  if (isEdit && editLoading) {
    return (
      <div className="space-y-6">
        <div>
          <h1 className="text-2xl font-black text-slate-900 tracking-tight">
            Editar Solicitud
          </h1>
          <p className="text-sm text-slate-400 mt-1">
            Cargando los datos del registro...
          </p>
        </div>
        <Card className="p-10 text-center">
          <div className="mx-auto h-8 w-8 animate-spin rounded-full border-2 border-brand-200 border-t-brand-600" />
        </Card>
      </div>
    );
  }

  if (isEdit && editLoadError) {
    return (
      <div className="space-y-6">
        <div>
          <h1 className="text-2xl font-black text-slate-900 tracking-tight">
            Editar Solicitud
          </h1>
          <p className="text-sm text-slate-400 mt-1">
            No se pudo abrir el registro.
          </p>
        </div>
        <Card className="space-y-4 p-6">
          <Alert type="error">{editLoadError}</Alert>
          <Button variant="secondary" onClick={() => navigate('/comercial/solicitudes')}>
            Volver al historial
          </Button>
        </Card>
      </div>
    );
  }

  if (!isEdit && !entryMode) {
    const modes = [
      { key: 'manual', Icon: PencilLine, title: 'Registro manual', text: 'Completa los datos directamente en el formulario.' },
      { key: 'ai', Icon: Sparkles, title: 'Registro asistido por IA', text: 'Carga tus documentos y deja que la IA extraiga automáticamente la información.' },
    ];
    return (
      <div className="space-y-6">
        <div>
          <h1 className="text-2xl font-black text-slate-900 tracking-tight">¿Cómo deseas registrar tu solicitud?</h1>
          <p className="text-sm text-slate-400 mt-1">Selecciona la modalidad que prefieras para ingresar la información.</p>
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          {modes.map(({ key, Icon, title, text }) => (
            <button
              key={key}
              type="button"
              onClick={() => setEntryMode(key)}
              className="flex flex-col items-start gap-4 rounded-2xl border border-slate-200 bg-white p-6 text-left shadow-sm transition-all duration-200 hover:-translate-y-0.5 hover:border-brand-300 hover:shadow-md focus:outline-none focus-visible:ring-2 focus-visible:ring-brand-400"
            >
              <span className="flex h-12 w-12 items-center justify-center rounded-xl bg-brand-50 text-brand-700">
                <Icon size={24} />
              </span>
              <span>
                <span className="block text-lg font-black text-slate-900">{title}</span>
                <span className="mt-1 block text-sm text-slate-500">{text}</span>
              </span>
            </button>
          ))}
        </div>
      </div>
    );
  }

  if (!form.requestType) {
    return (
      <div className="space-y-6">
        <div>
          <h1 className="text-2xl font-black text-slate-900 tracking-tight">
            {isEdit ? 'Editar Solicitud' : 'Registrar Solicitud'}
          </h1>
          <p className="text-sm text-slate-400 mt-1">
            Selecciona el tipo de solicitud para continuar.
          </p>
        </div>
        <Card className="p-4 sm:p-6">
          {requestTypeSelector}
        </Card>
      </div>
    );
  }

  if (!isEdit && entryMode === 'ai' && (isRetiroLike || isNewContract) && !retirementReady) {
    return (
      <div className="space-y-6">
        <div>
          <h1 className="text-2xl font-black text-slate-900 tracking-tight">
            {isBajaTemporal ? 'Registrar baja temporal' : isRetiro ? 'Registrar retiro' : 'Registrar nuevo contrato'}
          </h1>
          <p className="text-sm text-slate-400 mt-1">
            Primero carga la orden para completar los datos.
          </p>
        </div>
        <Card className="p-4 sm:p-6">
          <div className="mb-5">{requestTypeSelector}</div>
          {retirementUploadPanel}
        </Card>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-black text-slate-900 tracking-tight">
          {isEdit ? 'Editar Solicitud' : 'Registrar Solicitud'}
        </h1>
        <p className="text-sm text-slate-400 mt-1">
          {isEdit
            ? `Actualiza la solicitud de ${form.clientName || 'cliente'}`
            : 'Nuevo registro de solicitud de cliente'}
        </p>
      </div>

      <Card className="p-6">
        <form onSubmit={(e) => { e.preventDefault(); setShowPreview(true); }} onPaste={handleDocumentPaste} className="space-y-5">
           {error && <Alert type="error">{error}</Alert>}
           {success && <Alert type="success">{success}</Alert>}

          {!isEdit && entryMode === 'ai' && (isRetiroLike || isNewContract) && (
            <div className="flex items-center justify-between gap-3 rounded-xl border border-brand-200 bg-brand-50/60 p-3">
              <p className="truncate text-sm font-semibold text-slate-700">{scanFile?.name || 'Orden procesada'}</p>
              <button type="button" onClick={clearScannedDocument} className="shrink-0 text-sm font-bold text-brand-700 hover:underline">
                Cambiar documento
              </button>
            </div>
          )}
          {scanError && <p className="rounded-xl bg-amber-50 px-4 py-3 text-sm font-semibold text-amber-800">{scanError}</p>}
          {scanNotice && <p className="rounded-xl bg-emerald-50 px-4 py-3 text-sm font-semibold text-emerald-800">{scanNotice}</p>}

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-bold text-slate-500 uppercase tracking-wider mb-1">Fecha</label>
              <div className="w-full px-4 py-3 rounded-xl bg-brand-50 border border-brand-200 text-brand-800 font-bold text-sm">
                {formatDate(form.date)}
              </div>
            </div>
            <Input label="Kardex *" name="clientCode" value={form.clientCode} onChange={handleChange} required placeholder="N° kardex" />
          </div>

          <div ref={dropdownRef} className="relative">
            <Input
              label="Nombre del Cliente *"
              value={query}
              onChange={(e) => { setSelectedCustomer(null); setForm(prev => ({ ...prev, clientName: e.target.value.toUpperCase() })); searchCustomers(e.target.value); }}
              placeholder="Escriba nombre o kardex del cliente..."
              autoComplete="off"
              required
            />
            {showDropdown && customers.length > 0 && (
              <ul className="absolute z-20 mt-1 w-full bg-white border-0 rounded-xl shadow-xl max-h-56 overflow-auto">
                {customers.map((c) => (
                  <li key={c.id}>
                    <button type="button" onClick={() => pickCustomer(c)}
                      className="w-full text-left px-4 py-3 hover:bg-brand-50 flex items-center justify-between gap-2 transition-colors">
                       <span>
                         <span className="block text-sm text-slate-700 font-medium">{c.name}</span>
                         {c.services?.length > 0 && (
                           <span className="mt-0.5 block text-xs text-slate-400">
                             {c.services.map((service) => service.plan).join(' · ')}
                           </span>
                         )}
                       </span>
                       <span className="text-xs font-mono text-slate-400 bg-slate-100 px-2 py-0.5 rounded">{c.code}</span>
                    </button>
                  </li>
                ))}
              </ul>
             )}
             {selectedCustomer?.services?.length > 0 && (
               <div className="mt-2 rounded-xl border border-emerald-100 bg-emerald-50/70 p-3">
                 <p className="text-xs font-bold uppercase tracking-wide text-emerald-700">
                   Servicios registrados
                 </p>
                 <div className="mt-1 flex flex-wrap gap-2">
                   {selectedCustomer.services.map((service) => (
                     <span key={service.id} className="rounded-full bg-white px-2.5 py-1 text-xs font-semibold text-emerald-800">
                       {service.plan} · {service.status}
                     </span>
                   ))}
                 </div>
               </div>
             )}
              {selectedCustomer?.softvServices?.length > 0 && (
                <div className="mt-2 rounded-xl border border-sky-100 bg-sky-50/70 p-3">
                 <p className="text-xs font-bold uppercase tracking-wide text-sky-700">
                   Servicios reportados por SOFTV
                 </p>
                 <div className="mt-1 flex flex-wrap gap-2">
                   {selectedCustomer.softvServices.map((service) => (
                     <span key={service.id} className="rounded-full bg-white px-2.5 py-1 text-xs font-semibold text-sky-800">
                       {service.raw_name} · {service.serviceStatusLabel}
                     </span>
                   ))}
                  </div>
                </div>
              )}
              {canPrefillFromContract && selectedCustomer && usableSourceContracts.length > 1 && (
                <div className="mt-2 rounded-xl border border-amber-100 bg-amber-50/70 p-3">
                  <Select
                    label="Contrato que se utilizará como actual"
                    value={selectedSourceContract?.id || ''}
                    onChange={(event) => {
                      const contract = usableSourceContracts.find(
                        (item) => String(item.id) === event.target.value,
                      );
                      applySourceContract(contract);
                    }}
                  >
                    <option value="">Seleccione el contrato</option>
                    {usableSourceContracts.map((contract) => (
                      <option key={contract.id} value={contract.id}>
                        {contract.plan} · {SERVICE_TYPE_LABELS[contract.service_type] || contract.service_type}
                      </option>
                    ))}
                  </Select>
                  <p className="mt-1 text-xs text-amber-700">
                    Se usará para precargar la información del cambio, adición o traslado.
                  </p>
                </div>
              )}
              {!query && !selectedCustomer && (
               <p className="text-xs text-slate-400 mt-1">Ingrese nombre o kardex; si no existe, se creara automaticamente.</p>
             )}
          </div>

          {isContract && <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <Input label="CI / Carnet de identidad" name="clientCi" value={form.clientCi} onChange={handleChange} placeholder="Número de carnet" />
            <Input label="Teléfono" name="clientPhone" value={form.clientPhone} onChange={handleChange} placeholder="Número de contacto" />
          </div>}

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            {requestTypeSelector}
            <Select
              label={(isCambio || isAdicion) ? 'Tipo de Servicio Nuevo *' : 'Tipo de Servicio *'}
              name="serviceType"
              value={form.serviceType}
              onChange={handleChange}
            >
              {SERVICE_TYPES
                .filter((t) => !isAdicion
                  || SERVICE_TYPE_TO_PLAN_TYPE[t.value] === 'combo')
                .map((t) => (
                  <option key={t.value} value={t.value}>{t.label}</option>
                ))}
            </Select>
          </div>

           {isAdicion && (
             <div className="space-y-4 rounded-2xl border-2 border-dashed border-emerald-200 bg-emerald-50/40 p-4">
               <p className="text-xs font-bold text-emerald-700 uppercase tracking-wider">
                 Servicio que tiene el cliente
               </p>
               <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                 <Select
                   label="Servicio actual *"
                   name="serviceTypeFrom"
                   value={form.serviceTypeFrom}
                   onChange={handleChange}
                   required
                 >
                   <option value="">--Seleccione--</option>
                   {additionCurrentOptions.map((t) => (
                     <option key={t.value} value={t.value}>{t.label}</option>
                   ))}
                 </Select>
                 <Select label="Servicio que se adiciona *" name="additionType" value={form.additionType} onChange={handleChange} required>
                   <option value="">--Seleccione--</option>
                   {ADDITION_TYPES.map((t) => (
                     <option key={t.value} value={t.value}>{t.label}</option>
                   ))}
                 </Select>
               </div>
               <p className="text-xs text-slate-500">
                 El nuevo servicio se registra como Combo. No requiere motivo.
               </p>
             </div>
           )}

          {isContract && (
            <div className="space-y-4 rounded-2xl border border-sky-200 bg-sky-50/60 p-4">
              <div><p className="text-sm font-black text-slate-800">Datos del contrato</p><p className="mt-1 text-xs text-slate-500">El medidor de luz se conserva en el contrato para detectar coincidencias posteriores.</p></div>
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                <Input label="Número de medidor de luz" name="meterNumber" value={form.meterNumber} onChange={handleChange} placeholder="Opcional si aún no está disponible" />
                <Select
                  label="Vendedor externo responsable (opcional)"
                  name="sellerUserId"
                  value={form.sellerUserId}
                  onChange={handleChange}
                >
                  <option value="">Sin vendedor externo</option>
                  {externalSellerOptions.map((seller) => (
                    <option key={seller.id} value={seller.id}>{seller.name}</option>
                  ))}
                </Select>
              </div>
              {coverageZoneSelect}
              {isNewContract && (
                <>
                  <Select
                    label="¿De dónde nos conociste? *"
                    name="canalCaptacionId"
                    value={form.canalCaptacionId}
                    onChange={handleChange}
                    disabled={canalesCaptacionLoading}
                    required
                  >
                    <option value="">
                      {canalesCaptacionLoading
                        ? 'Cargando canales...'
                        : 'Seleccione un canal'}
                    </option>
                    {canalCaptacionOptions.map((canal) => (
                      <option key={canal.id} value={canal.id}>
                        {canal.nombre}{canal.activo === false ? ' (inactivo)' : ''}
                      </option>
                    ))}
                  </Select>
                  {canalesCaptacionError && (
                    <p className="text-xs text-red-600">{canalesCaptacionError}</p>
                  )}
                </>
              )}
              <div className="rounded-xl border border-sky-100 bg-white/80 px-4 py-3">
                <span className="block text-xs font-semibold uppercase tracking-wide text-slate-500">
                  Origen automático
                </span>
                <span className="mt-1 block text-sm font-bold text-slate-800">
                  {contractOriginLabel}
                </span>
              </div>
            </div>
          )}

          {isTransfer && (
            <div className="rounded-2xl border border-sky-200 bg-sky-50/40 p-4 space-y-5">
              <div className="flex items-center gap-3">
                <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-sky-100 text-sky-700"><Route size={18} /></span>
                <div>
                  <p className="text-sm font-bold text-sky-900">Ruta del traslado</p>
                  <p className="text-xs text-sky-700">Registra el domicilio de destino y la información operativa.</p>
                </div>
              </div>
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                <Input label="Domicilio actual" name="transferCurrentAddress" value={form.transferCurrentAddress} onChange={handleChange} placeholder="Si está disponible" />
                <Input label="Nuevo domicilio *" name="transferNewAddress" value={form.transferNewAddress} onChange={handleChange} placeholder="Calle y número" required />
                {coverageZoneSelect}
                <Input label="Referencias" name="transferReferences" value={form.transferReferences} onChange={handleChange} placeholder="Puntos de referencia" />
              </div>
              <RadioChoiceGroup
                label="Croquis físico"
                name="transferHasSketch"
                value={form.transferHasSketch === null ? '' : String(form.transferHasSketch)}
                onChange={(event) => setForm((prev) => ({ ...prev, transferHasSketch: event.target.value === 'true' }))}
                options={[
                  { value: 'true', label: 'Entregado', description: 'El cliente presentó el croquis.', icon: <Check size={15} /> },
                  { value: 'false', label: 'Pendiente', description: 'Operaciones debe gestionar la ubicación.', icon: <MapPin size={15} /> },
                ]}
              />
              <p className="text-xs text-slate-500">La validación de cobertura, la ubicación por QR y la asignación de técnicos corresponden a Operaciones.</p>
            </div>
          )}

          {isCambio && (
            <div className="rounded-2xl border-2 border-dashed border-amber-200 bg-amber-50/40 p-4 space-y-4">
              <p className="text-xs font-bold text-amber-700 uppercase tracking-wider">
                Servicio que tiene el cliente
              </p>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <Select
                  label="Plan Anterior *"
                  name="planFromId"
                  value={form.planFromId}
                  onChange={handlePreviousPlanChange}
                  required
                >
                  <option value="">--Seleccione plan anterior--</option>
                  {['internet', 'tv', 'combo'].map((family) => {
                    const group = previousPlanOptions.filter((p) => p.type === family);
                    if (!group.length) return null;
                    return (
                      <optgroup key={family} label={FAMILY_LABELS[family]}>
                        {group.map((p) => (
                          <option key={p.id} value={p.id}>
                            {p.code} - {p.label}{p.legacy ? ' (Anterior)' : ''}
                          </option>
                        ))}
                      </optgroup>
                    );
                  })}
                </Select>
                <Select
                  label="Tipo de Servicio Anterior *"
                  name="serviceTypeFrom"
                  value={form.serviceTypeFrom}
                  onChange={handleChange}
                  required
                  disabled={!form.planFromId}
                >
                  <option value="">--Seleccione--</option>
                  {SERVICE_TYPES
                    .filter((t) => !previousFamily
                      || SERVICE_TYPE_TO_PLAN_TYPE[t.value] === previousFamily)
                    .map((t) => (
                      <option key={t.value} value={t.value}>{t.label}</option>
                    ))}
                </Select>
              </div>
              <p className="text-xs text-slate-500">
                Se deduce del plan anterior. Corrijalo solo si el cliente tiene
                otra variante de la misma familia.
              </p>
            </div>
          )}

          <div className={isCambio ? 'rounded-2xl border-2 border-dashed border-brand-200 bg-brand-50/40 p-4 space-y-4' : ''}>
            {isCambio && (
              <p className="text-xs font-bold text-brand-700 uppercase tracking-wider">
                Servicio nuevo
              </p>
            )}
            <Select label="Paquete / Plan *" name="planId" value={form.planId} onChange={handleChange} required>
              <option value="">Seleccionar plan...</option>
              <optgroup label="Planes vigentes">
                {currentPlans.map((p) => (
                  <option key={p.id} value={p.id}>{p.label} - {parseFloat(p.monthly).toFixed(0)} Bs</option>
                ))}
              </optgroup>
              {(isRetiro || isTransfer) && legacyPlans.length > 0 && (
                <optgroup label="Planes anteriores">
                  {legacyPlans.map((p) => (
                    <option key={p.id} value={p.id}>{p.label} - {parseFloat(p.monthly).toFixed(0)} Bs</option>
                  ))}
                </optgroup>
              )}
            </Select>
          </div>

          {isServiceChange && (
            <div className="flex items-center gap-2 rounded-xl bg-violet-50 border border-violet-200 px-4 py-3">
              <span className="text-xs font-bold text-violet-700 uppercase tracking-wider">
                Conversion de servicio
              </span>
              <span className="text-sm font-semibold text-violet-900">
                {FAMILY_LABELS[previousFamily]} → {FAMILY_LABELS[currentFamily]}
              </span>
              <span className="text-xs text-violet-600">
                (se registra como CAMBIO DE PLAN)
              </span>
            </div>
          )}

          {samePlanSelected && (
            <Alert type="error">
              El plan anterior y el nuevo son el mismo. Elija otro plan, o
              registre la solicitud con otro tipo.
            </Alert>
          )}

          {isCambio && (
            <Select label="Motivo del Cambio *" name="motivoId" value={form.motivoId} onChange={handleChange} required>
              <option value="">Seleccionar motivo...</option>
              {motivosCambio.map((m) => <option key={m.id} value={m.id}>{m.nombre}</option>)}
            </Select>
          )}

          {isRetiroLike && (
            <div className="space-y-4 rounded-2xl border border-amber-200 bg-amber-50/50 p-4">
              <Select label={isBajaTemporal ? 'Motivo de la baja temporal *' : 'Motivo del Retiro *'} name="motivoId" value={form.motivoId} onChange={handleChange} required>
                <option value="">Seleccionar motivo...</option>
                {motivosRetiro.map((m) => <option key={m.id} value={m.id}>{m.nombre}</option>)}
              </Select>
              {isBajaTemporal && (
                <Input
                  label="Fecha prevista de retorno *"
                  type="date"
                  name="scheduledReturnDate"
                  value={form.scheduledReturnDate}
                  onChange={handleChange}
                  required
                />
              )}
              <RadioChoiceGroup
                label="Entrega de equipo"
                name="equipmentDelivered"
                value={form.equipmentDelivered === null ? '' : String(form.equipmentDelivered)}
                 onChange={(event) => setForm((prev) => ({
                   ...prev,
                   equipmentDelivered: event.target.value === 'true',
                   equipmentRecoveryRequired: event.target.value !== 'true',
                    equipmentSerial: event.target.value === 'true' ? prev.equipmentSerial : '',
                 }))}
                options={[
                  { value: 'true', label: 'Sí, trae equipo', description: 'Se enviará a recepción pendiente de Inventario.', icon: <Package size={15} /> },
                   { value: 'false', label: 'No, requiere retiro de equipo', description: 'Se generará una orden de retiro de equipo para su posterior gestión operativa.', icon: <Check size={15} /> },
                ]}
              />
              {form.equipmentDelivered && (
                <div className="space-y-2">
                  <Input label="Serie del equipo *" value={form.equipmentSerial} onChange={(event) => { setForm((prev) => ({ ...prev, equipmentSerial: event.target.value.toUpperCase() })); setEquipmentLookup(null); setEquipmentLookupError(''); }} onBlur={(event) => lookupEquipment(event.target.value)} placeholder="Escanea o escribe la serie" autoComplete="off" required />
                  {equipmentLookup && <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-3 py-2 text-xs text-emerald-800">Equipo identificado: <strong>{equipmentLookup.articulo.marca} {equipmentLookup.articulo.modelo}</strong> · {equipmentLookup.articulo.tipo.nombre}. No se creará otro registro.</div>}
                   {equipmentLookupError && <p className="text-xs font-semibold text-amber-700">{equipmentLookupError} Puedes registrar la solicitud; la serie quedará pendiente de identificación.</p>}
                </div>
              )}
            </div>
          )}

          {isRecontratacion && (
            <div className="rounded-2xl border border-violet-200 bg-violet-50/40 p-4 space-y-5">
              <div className="flex items-center gap-3">
                <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-violet-100 text-violet-700"><Package size={18} /></span>
                <div>
                  <p className="text-sm font-bold text-violet-900">Condiciones de la recontratación</p>
                  <p className="text-xs text-violet-700">Define el equipo, la visita y el estado de pago del cliente.</p>
                </div>
              </div>
              <RadioChoiceGroup
                label="Equipo del cliente"
                name="equipmentRetained"
                value={form.equipmentRetained === null ? '' : String(form.equipmentRetained)}
                onChange={(e) => setForm((prev) => ({ ...prev, equipmentRetained: e.target.value === 'true' }))}
                options={[
                  { value: 'true', label: 'Conservar equipo', description: 'Se mantiene el router/ONU actual.', icon: <Package size={15} /> },
                  { value: 'false', label: 'Reemplazar equipo', description: 'Se requiere un equipo nuevo.', icon: <Wrench size={15} /> },
                ]}
              />
              <RadioChoiceGroup
                label="Atención técnica"
                name="requiresTechnicalVisit"
                value={form.requiresTechnicalVisit === null ? '' : String(form.requiresTechnicalVisit)}
                onChange={(e) => setForm((prev) => ({ ...prev, requiresTechnicalVisit: e.target.value === 'true' }))}
                options={[
                  { value: 'true', label: 'Requiere visita', description: 'Debe programarse una visita técnica.', icon: <Wrench size={15} /> },
                  { value: 'false', label: 'Sin visita', description: 'No se necesita visita técnica.', icon: <Check size={15} /> },
                ]}
              />
              <RadioChoiceGroup
                label="Situación de pago"
                name="debtApplies"
                value={String(form.debtApplies)}
                onChange={(e) => setForm((prev) => ({ ...prev, debtApplies: e.target.value === 'true', debtAmount: e.target.value === 'true' ? prev.debtAmount : '' }))}
                options={[
                  { value: 'false', label: 'Sin adeudo', description: 'No se suma ningún importe pendiente.', icon: <Check size={15} /> },
                  { value: 'true', label: 'Tiene adeudo', description: 'Se agregará al total a cobrar.', icon: <ReceiptText size={15} /> },
                ]}
              />
              {form.debtApplies && (
                <Input label="Monto del adeudo (Bs) *" name="debtAmount" type="number" min="0.01" step="0.01" value={form.debtAmount} onChange={handleChange} required />
              )}
            </div>
          )}

          <Input label="Comentarios (opcional)" name="notes" value={form.notes} onChange={handleChange} placeholder="Notas internas" />

          {/* Price mode selection */}
          {selectedPlan && (promotions.length > 0 || (isEdit && selectedPromotion)) && !isTransfer && (
            <div className="bg-slate-50 rounded-2xl p-5 space-y-3 border border-slate-100">
              <h3 className="text-xs font-bold text-slate-400 uppercase tracking-wider">Modalidad de precio</h3>
              <div className="space-y-2">
                <label className="flex items-start gap-3 p-3 rounded-xl border-2 cursor-pointer transition-all hover:bg-white"
                  style={{ borderColor: priceMode === 'normal' ? 'rgb(99 102 241)' : 'rgb(226 232 240)' }}>
                  <input type="radio" name="priceMode" value="normal"
                    checked={priceMode === 'normal'}
                    onChange={() => handlePriceModeChange('normal', null)}
                    className="mt-0.5 text-brand-600 focus:ring-brand-500" />
                  <div className="flex-1">
                    <div className="font-semibold text-sm text-slate-900">Precio normal</div>
                    <div className="text-xs text-slate-500 mt-1">
                      Instalacion: {(isAdicion || isCambio) ? '0.00' : parseFloat(selectedPlan.installation).toFixed(2)} Bs
                      {' | '}
                      Mensualidad: {parseFloat(selectedPlan.monthly).toFixed(2)} Bs
                    </div>
                  </div>
                  <div className="font-bold text-sm text-slate-700">
                    {parseFloat(isRetiroLike || isAdicion || isCambio ? selectedPlan.monthly : selectedPlan.total).toFixed(2)} Bs
                  </div>
                </label>
                {promotions.map((promo) => {
                  const promoInst = promo.apply_installation
                    ? parseFloat(promo.installation_price)
                    : parseFloat(selectedPlan.installation);
                  const promoMonthly = promo.apply_monthly
                    ? parseFloat(promo.monthly_price)
                    : parseFloat(selectedPlan.monthly);
                  const promoTotal = isRetiroLike || isAdicion || isCambio ? promoMonthly : promoMonthly + promoInst;
                  const concepts = [];
                  if (promo.apply_installation) concepts.push(`Inst: ${parseFloat(promo.installation_price).toFixed(2)} Bs`);
                  if (promo.apply_monthly) concepts.push(`Mensual: ${parseFloat(promo.monthly_price).toFixed(2)} Bs`);
                  return (
                    <label key={promo.id}
                      className="flex items-start gap-3 p-3 rounded-xl border-2 cursor-pointer transition-all hover:bg-white"
                      style={{ borderColor: priceMode === 'promo' && selectedPromotion?.id === promo.id ? 'rgb(99 102 241)' : 'rgb(226 232 240)' }}>
                      <input type="radio" name="priceMode" value={`promo-${promo.id}`}
                        checked={priceMode === 'promo' && selectedPromotion?.id === promo.id}
                        onChange={() => handlePriceModeChange('promo', promo)}
                        className="mt-0.5 text-brand-600 focus:ring-brand-500" />
                      <div className="flex-1">
                        <div className="font-semibold text-sm text-slate-900">Promocion {promo.name}</div>
                        <div className="text-xs text-emerald-600 font-medium mt-0.5">
                          {concepts.join(' | ')}
                        </div>
                        <div className="text-xs text-slate-500 mt-1">
                          Instalacion: {(isAdicion || isCambio) ? '0.00' : promoInst.toFixed(2)} Bs
                          {' | '}
                          Mensualidad: {promoMonthly.toFixed(2)} Bs
                        </div>
                      </div>
                      <div className="font-bold text-sm text-emerald-700">
                        {promoTotal.toFixed(2)} Bs
                      </div>
                    </label>
                  );
                })}
              </div>
            </div>
          )}

          {/* Preview */}
          {selectedPlan && (
            <div className="bg-slate-50 rounded-2xl p-5 space-y-3 border border-slate-100">
              <h3 className="text-xs font-bold text-slate-400 uppercase tracking-wider">Vista Previa</h3>
              <div className="grid grid-cols-2 gap-3 text-sm">
                <div><span className="text-slate-400">Fecha:</span></div>
                <div className="font-medium">{formatDate(form.date)}</div>
                <div><span className="text-slate-400">Kardex:</span></div>
                <div className="font-medium">{form.clientCode || '—'}</div>
                <div><span className="text-slate-400">Cliente:</span></div>
                <div className="font-medium">{form.clientName || '—'}</div>
                <div><span className="text-slate-400">Solicitud:</span></div>
                <div className="font-medium">{getRequestLabel(form.requestType)}</div>
                {isCambio && selectedPreviousPlan ? (
                  <>
                    <div><span className="text-slate-400">Servicio anterior:</span></div>
                    <div className="font-medium">{SERVICE_TYPE_LABELS[form.serviceTypeFrom] || FAMILY_LABELS[previousFamily]}</div>
                    <div><span className="text-slate-400">Plan anterior:</span></div>
                    <div className="font-medium">{selectedPreviousPlan.label}</div>
                  </>
                ) : (
                  <>
                    <div><span className="text-slate-400">Servicio:</span></div>
                    <div className="font-medium">{getServiceLabel(form.serviceType)}</div>
                  </>
                )}
                {isCambio && (
                  <>
                    <div><span className="text-slate-400">Servicio nuevo:</span></div>
                    <div className="font-medium">{getServiceLabel(form.serviceType)}</div>
                  </>
                )}
                <div><span className="text-slate-400">Plan:</span></div>
                <div className="font-medium">{selectedPlan.label}</div>
                {selectedPromotion && (
                  <>
                    <div><span className="text-slate-400">Promocion:</span></div>
                    <div className="font-medium text-emerald-600">{selectedPromotion.name}</div>
                  </>
                )}
                <div><span className="text-slate-400">Instalacion:</span></div>
                <div className="font-medium">{effectivePrices.installation.toFixed(2)} Bs</div>
                <div><span className="text-slate-400">Mensualidad:</span></div>
                <div className="font-medium">{effectivePrices.monthly.toFixed(2)} Bs</div>
                 <div><span className="text-slate-400">Monto total:</span></div>
                 <div className="font-bold text-brand-700">Bs. {totalWithDebt.toFixed(2)}</div>
                {isRecontratacion && (
                  <>
                    <div><span className="text-slate-400">Adeudo:</span></div>
                    <div className="font-medium">{form.debtApplies ? `${Number(form.debtAmount || 0).toFixed(2)} Bs` : '0.00 Bs'}</div>
                  </>
                )}
                {getMotivoLabel() && (
                  <>
                    <div><span className="text-slate-400">Motivo:</span></div>
                    <div className="font-medium">{getMotivoLabel()}</div>
                  </>
                )}
                {form.notes && (
                  <>
                    <div><span className="text-slate-400">Comentarios:</span></div>
                    <div className="font-medium">{form.notes}</div>
                  </>
                )}
              </div>
            </div>
          )}

          <Button type="submit" size="lg" className="w-full" disabled={!form.planId || samePlanSelected || (requiresCoverageZone && (!form.coverageZoneId || coverageZonesLoading || coverageZoneSelectionError)) || ((isCambio || isRetiroLike) && !form.motivoId) || (isRetiroLike && (form.equipmentDelivered === null || (form.equipmentDelivered && !form.equipmentSerial.trim()))) || (isBajaTemporal && !form.scheduledReturnDate) || (isRecontratacion && (form.equipmentRetained === null || form.requiresTechnicalVisit === null || (form.debtApplies && (!form.debtAmount || Number(form.debtAmount) <= 0)))) || (isTransfer && (!form.transferNewAddress.trim() || form.transferHasSketch === null || !hasTransferTariff))}>
            {isEdit ? 'Revisar y Guardar' : 'Revisar Registro'}
          </Button>
        </form>
      </Card>

      {showPreview && (
        <SalePreviewModal
          sale={previewSale}
          title={isEdit ? 'Confirmar Edición' : 'Confirmar Registro'}
          subtitle="Revise los datos antes de guardar"
          onClose={() => setShowPreview(false)}
          onConfirm={handleSubmit}
          confirmLabel={isEdit ? 'Guardar cambios' : 'Confirmar'}
          loading={loading}
        />
      )}
    </div>
  );
}
