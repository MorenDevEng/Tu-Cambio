// ============================================================================
// Tu-Cambio — Conversor en tiempo real
// ============================================================================

// Elementos principales
const fromAmount = document.getElementById('fromAmount');
const toAmount = document.getElementById('toAmount');
const fromCurrency = document.getElementById('fromCurrency');
const toCurrency = document.getElementById('toCurrency');
const swapButton = document.getElementById('swapButton');
const totalReceive = document.getElementById('totalReceive');
const tasaDeCambio = document.getElementById('tasa-cambio');
const botonLimpiador = document.getElementById('Boton-Limpiador');

// Símbolos de monedas
const fromCurrencySymbol = document.getElementById('fromCurrencySymbol');
const toCurrencySymbol = document.getElementById('toCurrencySymbol');

// Iconos superiores (From)
const imgBinanceSuperior = document.getElementById('icon-bin-sup');
const imgVESSuperior = document.getElementById('icon-ves-sup');
const imgUSDSuperior = document.getElementById('icon-usd-sup');
const imgEURSuperior = document.getElementById('icon-eur-sup');

// Iconos inferiores (To)
const imgBinanceInferior = document.getElementById('icon-bin-inf');
const imgUSDInferior = document.getElementById('icon-usd-inf');
const imgVESInferior = document.getElementById('icon-ves-inf');
const imgEURInferior = document.getElementById('icon-eur-inf');

// Referencias dinámicas en el card "Recibes"
const refBinance = document.getElementById('refBinance');
const refBcv = document.getElementById('refBcv');
const refEur = document.getElementById('refEur');

// Tasas desde el body (iniciales)
const body = document.body;
let bcvRate = parseFloat(body.dataset.bcv) || 0;
let usdtRate = parseFloat(body.dataset.usdt) || 0;
let euroRate = parseFloat(body.dataset.euro) || 0;

// Símbolos de monedas para UI
const moneyDolar = '$';
const moneyBolivar = 'Bs';
const moneyEuro = '€';

// Monedas disponibles (orden importa para auto-ajuste)
const CURRENCIES = ['VES', 'USD', 'USDT', 'EUR'];
const CURRENCY_LABELS = {
  VES: { symbol: moneyBolivar, name: 'Bs' },
  USD: { symbol: moneyDolar, name: 'USD' },
  USDT: { symbol: moneyDolar, name: 'USDT' },
  EUR: { symbol: moneyEuro, name: 'EUR' }
};

const RATE_KEYS = {
  VES: null,       // base
  USD: 'bcvRate',
  USDT: 'usdtRate',
  EUR: 'euroRate'
};

// ============================================================================
// Utilidades de parsing/formatting (formato regional ES: 9.000,10)
// ============================================================================

/**
 * Normaliza un string de entrada a número float.
 * Acepta: "9.000,10" | "9.000" | "10,5" | "10,50" | "1000.10" | "1,234.56" | " 9.000,10 Bs "
 * Reglas:
 * - Si hay coma Y punto: detectar cuál es separador de miles (el que aparece cada 3 dígitos)
 * - Si solo hay coma: decimal europeo → elimina puntos de miles, cambia coma por punto
 * - Si solo hay puntos: miles si grupos de 3, sino decimal US
 * - Limpia símbolos (Bs, $, USDT, espacios)
 */
function parseAmount(input) {
  if (!input || typeof input !== 'string') return 0;
  
  // Limpiar símbolos y espacios
  let cleaned = input.trim().replace(/[$\s]|Bs|USD|EUR|USDT/gi, '');
  
  if (!cleaned) return 0;
  
  const hasComma = cleaned.includes(',');
  const hasDot = cleaned.includes('.');
  
  // Caso 1: ambos separadores presentes → detectar cuál es miles vs decimal
  if (hasComma && hasDot) {
    const commaIdx = cleaned.indexOf(',');
    const dotIdx = cleaned.indexOf('.');
    const lastComma = cleaned.lastIndexOf(',');
    const lastDot = cleaned.lastIndexOf('.');
    
    // El separador decimal es el ÚLTIMO que aparece
    // El separador de miles aparece antes y agrupa de 3 en 3
    if (lastComma > lastDot) {
      // Coma es decimal (europeo): 1.234,56
      cleaned = cleaned.replace(/\./g, '').replace(',', '.');
    } else {
      // Punto es decimal (US): 1,234.56
      cleaned = cleaned.replace(/,/g, '');
    }
    const val = parseFloat(cleaned);
    return isNaN(val) ? 0 : val;
  }
  
  // Caso 2: solo coma → decimal europeo (9.000,10 o 10,5)
  if (hasComma) {
    cleaned = cleaned.replace(/\./g, '').replace(',', '.');
    const val = parseFloat(cleaned);
    return isNaN(val) ? 0 : val;
  }
  
  // Caso 3: solo puntos → heurística miles vs decimal US
  if (hasDot) {
    const parts = cleaned.split('.');
    const lastPart = parts[parts.length - 1];
    if (lastPart.length === 3 && parts.length > 1) {
      // Probablemente miles: 9.000 → 9000
      cleaned = cleaned.replace(/\./g, '');
    }
    // Si último grupo tiene 1-2 dígitos → decimal US (1000.10), mantener
  }
  
  const val = parseFloat(cleaned);
  return isNaN(val) ? 0 : val;
}

/**
 * Formatea un número para mostrar en UI (es-ES: miles con ., decimal con ,)
 * Si el usuario está escribiendo (typing), preserva la entrada cruda si termina en , o .
 */
function formatAmount(value, isTyping = false) {
  if (value === 0 || value === null || value === undefined || isNaN(value)) {
    return '0,00';
  }
  
  // Para typing, no formatear aún si es entrada parcial
  if (isTyping) {
    return value.toLocaleString('es-ES', {
      minimumFractionDigits: 2,
      maximumFractionDigits: 2,
      useGrouping: true
    });
  }
  
  return value.toLocaleString('es-ES', {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
    useGrouping: true
  });
}

/**
 * Obtiene la tasa para una moneda (VES = 1 base)
 */
function getRateFor(currency) {
  if (currency === 'VES') return 1;
  const key = RATE_KEYS[currency];
  return key ? window[key] : 0;
}

/**
 * Convierte monto de una moneda a otra usando tasas cruzadas consistentes
 * Todas las tasas están expresadas en VES por unidad de la moneda
 * - USD: 1 USD = bcvRate VES
 * - USDT: 1 USDT = usdtRate VES
 * - EUR: 1 EUR = euroRate VES
 * - VES: base (1 VES = 1 VES)
 */
function convertAmount(amount, fromCurr, toCurr) {
  if (fromCurr === toCurr) return amount;
  
  const fromRate = getRateFor(fromCurr);
  const toRate = getRateFor(toCurr);
  
  if (fromRate <= 0 || toRate <= 0) return 0;
  
  // Convertir todo a VES primero, luego a destino
  const amountInVES = amount * fromRate;
  return amountInVES / toRate;
}

/**
 * Obtiene el siguiente currency válido (cíclico) excluyendo el actual
 */
function getNextCurrency(current, exclude = null) {
  const available = CURRENCIES.filter(c => c !== current && c !== exclude);
  return available[0] || CURRENCIES[0];
}

/**
 * Actualiza visibilidad de opciones en selects (oculta la moneda seleccionada en el otro)
 */
function updateSelectOptions() {
  const fromVal = fromCurrency.value;
  const toVal = toCurrency.value;
  
  // From options
  Array.from(fromCurrency.options).forEach(opt => {
    if (opt.value === toVal) {
      opt.classList.add('hidden');
    } else {
      opt.classList.remove('hidden');
    }
  });
  
  // To options
  Array.from(toCurrency.options).forEach(opt => {
    if (opt.value === fromVal) {
      opt.classList.add('hidden');
    } else {
      opt.classList.remove('hidden');
    }
  });
  
  // Auto-ajustar si coinciden (no debería pasar con lo de arriba, pero por seguridad)
  if (fromVal === toVal) {
    const next = getNextCurrency(fromVal);
    toCurrency.value = next;
  }
}

/**
 * Actualiza iconos y símbolos según moneda seleccionada
 */
function updateIconsAndSymbols() {
  const fromCurr = fromCurrency.value;
  const toCurr = toCurrency.value;
  
  // Ocultar todos
  [imgBinanceSuperior, imgVESSuperior, imgUSDSuperior, imgEURSuperior,
   imgBinanceInferior, imgUSDInferior, imgVESInferior, imgEURInferior].forEach(el => {
    if (el) el.classList.add('hidden');
  });
  
  // Icono From
  const fromIcons = { VES: imgVESSuperior, USD: imgUSDSuperior, USDT: imgBinanceSuperior, EUR: imgEURSuperior };
  if (fromIcons[fromCurr]) fromIcons[fromCurr].classList.remove('hidden');
  fromCurrencySymbol.textContent = CURRENCY_LABELS[fromCurr].symbol;
  
  // Icono To
  const toIcons = { VES: imgVESInferior, USD: imgUSDInferior, USDT: imgBinanceInferior, EUR: imgEURInferior };
  if (toIcons[toCurr]) toIcons[toCurr].classList.remove('hidden');
  toCurrencySymbol.textContent = CURRENCY_LABELS[toCurr].symbol;
}

/**
 * Calcula y actualiza el monto destino y referencias dinámicas
 */
function calculateTo() {
  const fromVal = parseAmount(fromAmount.value);
  const fromCurr = fromCurrency.value;
  const toCurr = toCurrency.value;
  
  // Actualizar iconos/símbolos
  updateIconsAndSymbols();
  updateSelectOptions();
  
  // Calcular resultado principal
  let result = 0;
  let displayRate = 0;
  
  if (fromVal > 0 && fromCurr !== toCurr) {
    result = convertAmount(fromVal, fromCurr, toCurr);
    displayRate = getRateFor(toCurr) / getRateFor(fromCurr); // tasa de cambio mostrada
  }
  
  // Actualizar tasa de cambio mostrada
  if (displayRate > 0) {
    if (toCurr === 'VES') {
      // Mostrar cuántos VES por 1 unidad de origen
      tasaDeCambio.textContent = `1 ${CURRENCY_LABELS[fromCurr].name} = ${getRateFor(fromCurr).toLocaleString('es-ES', {minimumFractionDigits: 2, maximumFractionDigits: 2})} VES`;
    } else {
      // Mostrar cuántas unidades de destino por 1 de origen
      tasaDeCambio.textContent = `1 ${CURRENCY_LABELS[fromCurr].name} = ${displayRate.toLocaleString('es-ES', {minimumFractionDigits: 2, maximumFractionDigits: 2})} ${CURRENCY_LABELS[toCurr].name}`;
    }
  }
  
  // Actualizar input destino
  if (!fromAmount.value || fromVal === 0) {
    toAmount.value = '';
    totalReceive.textContent = '';
  } else {
    toAmount.value = formatAmount(result);
    totalReceive.textContent = formatAmount(result);
  }
  
  // ===== REFERENCIAS DINÁMICAS EN CARD "RECIBES" =====
  updateReferenceRates(fromVal, fromCurr);
}

/**
 * Actualiza las filas de referencia en el card "TÚ RECIBES"
 * - Si FROM es VES: muestra equivalente en USD, USDT, EUR (con sus símbolos)
 * - Si FROM es USD/USDT/EUR: muestra equivalente en VES (Bs) para cada tasa
 * - Si input vacío/0: muestra 0 formateado con moneda correspondiente
 */
function updateReferenceRates(fromVal, fromCurr) {
  const isFromVES = fromCurr === 'VES';
  const hasValue = fromVal > 0;
  
  // Referencias a actualizar (elementos con data-rate)
  const refElements = document.querySelectorAll('#referenceRates .ref-value');
  
  refElements.forEach(el => {
    const rateType = el.dataset.rate; // 'usdt', 'bcv', 'eur'
    const currencyEl = el.closest('.flex').querySelector('.ref-currency');
    let displayValue = 0;
    let displayCurrency = '';
    
    if (isFromVES) {
      // FROM = VES → mostrar cuánto vale en cada moneda extranjera
      const rate = getRateFor(rateType.toUpperCase());
      if (rate > 0) {
        displayValue = hasValue ? fromVal / rate : 0;
      }
      displayCurrency = CURRENCY_LABELS[rateType.toUpperCase()].symbol;
    } else {
      // FROM = USD/USDT/EUR → mostrar cuántos VES (Bs) equivalen según cada tasa
      const fromRate = getRateFor(fromCurr);
      const refRate = getRateFor(rateType.toUpperCase());
      if (fromRate > 0 && refRate > 0) {
        // Convertir fromVal (en fromCurr) a VES usando fromRate,
        // luego expresar ese monto en VES según la tasa de referencia
        // En realidad: monto en fromCurr * fromRate = VES totales
        // Para mostrar "equivalente en VES según tasa X": son los mismos VES totales
        // Pero la idea es: si convierto usando tasa X, cuántos VES doy?
        // Respuesta: fromVal * fromRate (siempre los mismos VES)
        // Sin embargo, la spec dice: "cada uno muestra la referencia equivalente en Bs calculada con su respectiva tasa"
        // Esto significa: cuánto valdrían los fromVal en VES si usara la tasa X
        // fromVal * refRate (si fromCurr fuera VES, pero no lo es)
        // Interpretación correcta: "Si yo tengo X USD, y quiero saber cuántos VES son según tasa BCV/USDT/EUR"
        // Como las tasas son VES por unidad, y fromVal ya está en fromCurr:
        // VES totales = fromVal * fromRate
        // Eso es independiente de la tasa de referencia...
        // 
        // Re-leyendo: "cada uno de los 3 iconos muestra la referencia equivalente en Bs (VES) calculada con su respectiva tasa"
        // Significa: para cada tasa (BCV, USDT, EUR), calcular: fromVal * tasa_respectiva
        // Pero fromVal está en USD/USDT/EUR, no en VES...
        // 
        // Creo que la intención es: mostrar el valor en VES del monto ingresado,
        // usando cada una de las 3 tasas como referencia de conversión.
        // Es decir: fromVal (en USD) * bcvRate = VES según BCV
        // fromVal (en USD) * usdtRate = VES según USDT
        // fromVal (en USD) * euroRate = VES según EUR
        // Esto tiene sentido como "referencia": qué obtendrías según cada mercado.
        displayValue = hasValue ? fromVal * refRate : 0;
      }
      displayCurrency = moneyBolivar;
    }
    
    el.textContent = formatAmount(displayValue);
    if (currencyEl) currencyEl.textContent = displayCurrency;
  });
}

/**
 * Limpia inputs y referencias
 */
function limpiarInput() {
  fromAmount.value = '';
  toAmount.value = '';
  totalReceive.textContent = '';
  tasaDeCambio.textContent = '';
  
  // Resetear referencias a 0
  updateReferenceRates(0, fromCurrency.value);
}

/**
 * Maneja el swap (inversión) con validación de moneda distinta
 */
function handleSwap() {
  const fromVal = fromCurrency.value;
  const toVal = toCurrency.value;
  
  // Intercambiar valores
  fromCurrency.value = toVal;
  toCurrency.value = fromVal;
  
  // Recalcular
  calculateTo();
  limpiarInput();
}

/**
 * Actualiza tasas desde el servidor (polling con JWT)
 */
async function actualizarTasas() {
  try {
    const res = await authenticatedFetch('/price/ves-prices');
    if (!res.ok) {
      throw new Error(`HTTP ${res.status}`);
    }
    const data = await res.json();
    
    // Actualizar tasas globales
    bcvRate = data.bcv_valor || 0;
    usdtRate = data.usdt_valor || 0;
    euroRate = data.euro_valor || 0;
    
    // Sincronizar con window para convertAmount
    window.bcvRate = bcvRate;
    window.usdtRate = usdtRate;
    window.euroRate = euroRate;
    
    // Actualizar elementos de tasa en la UI (hero row + diferencia)
    document.querySelectorAll('.precio_bcv').forEach(el => el.textContent = bcvRate.toLocaleString('es-ES', {minimumFractionDigits: 2, maximumFractionDigits: 2}));
    document.querySelectorAll('.precio_usdt').forEach(el => el.textContent = usdtRate.toLocaleString('es-ES', {minimumFractionDigits: 2, maximumFractionDigits: 2}));
    document.querySelectorAll('.precio_euro').forEach(el => el.textContent = euroRate.toLocaleString('es-ES', {minimumFractionDigits: 2, maximumFractionDigits: 2}));
    
    const diffEl = document.querySelector('.diferencia');
    if (diffEl) diffEl.textContent = (usdtRate - bcvRate).toLocaleString('es-ES', {minimumFractionDigits: 2, maximumFractionDigits: 2});
    
    // Actualizar referencias dinámicas con nuevas tasas
    calculateTo();
    
  } catch (err) {
    console.error('Error actualizando tasas:', err);
    // No romper la UI, solo log
  }
}

// ============================================================================
// JWT Token Management for polling
// ============================================================================

let pollingToken = null;
let tokenExpiry = 0;

/**
 * Obtiene un nuevo JWT del endpoint público /api/polling-token
 */
async function fetchPollingToken() {
  try {
    const res = await fetch('/api/polling-token');
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const data = await res.json();
    pollingToken = data.token;
    // Calcular expiración (con margen de 30s)
    tokenExpiry = Date.now() + (data.expires_in || 3600) * 1000 - 30000;
    console.log('[Polling] Token obtenido, expira en', Math.round((data.expires_in || 3600) / 60), 'min');
    return pollingToken;
  } catch (err) {
    console.error('[Polling] Error obteniendo token:', err);
    pollingToken = null;
    tokenExpiry = 0;
    throw err;
  }
}

/**
 * Asegura que tenemos un token válido (renueva si expira pronto)
 */
async function ensureValidToken() {
  if (!pollingToken || Date.now() >= tokenExpiry) {
    await fetchPollingToken();
  }
  return pollingToken;
}

/**
 * Fetch con autenticación JWT y manejo automático de 401/renovación
 */
async function authenticatedFetch(url, options = {}) {
  await ensureValidToken();
  
  const headers = {
    'Authorization': `Bearer ${pollingToken}`,
    ...options.headers
  };
  
  const res = await fetch(url, { ...options, headers });
  
  // Si 401, renovar token y reintentar una vez
  if (res.status === 401) {
    console.warn('[Polling] 401 recibido, renovando token...');
    pollingToken = null;
    tokenExpiry = 0;
    await fetchPollingToken();
    
    const retryHeaders = {
      'Authorization': `Bearer ${pollingToken}`,
      ...options.headers
    };
    return fetch(url, { ...options, headers: retryHeaders });
  }
  
  return res;
}

// ============================================================================
// Event Listeners
// ============================================================================

// Input amount (tiempo real) - parsing tolerante mientras escribe
fromAmount.addEventListener('input', (e) => {
  // Permitir escritura libre (no formatear mientras escribe)
  // Solo validar/calcular
  calculateTo();
});

// Paste: normalizar inmediatamente
fromAmount.addEventListener('paste', (e) => {
  e.preventDefault();
  const pasted = (e.clipboardData || window.clipboardData).getData('text');
  const normalized = parseAmount(pasted);
  fromAmount.value = formatAmount(normalized);
  calculateTo();
});

// Change en selects
fromCurrency.addEventListener('change', () => {
  // Auto-ajustar destino si coincide
  if (fromCurrency.value === toCurrency.value) {
    toCurrency.value = getNextCurrency(fromCurrency.value);
  }
  calculateTo();
});

toCurrency.addEventListener('change', () => {
  // Auto-ajustar origen si coincide
  if (toCurrency.value === fromCurrency.value) {
    fromCurrency.value = getNextCurrency(toCurrency.value);
  }
  calculateTo();
});

// Swap button
swapButton.addEventListener('click', handleSwap);

// Botón limpiar
botonLimpiador.addEventListener('click', limpiarInput);

// Inicializar tasas en window para convertAmount
window.bcvRate = bcvRate;
window.usdtRate = usdtRate;
window.euroRate = euroRate;

// Inicialización
updateSelectOptions();
updateIconsAndSymbols();
calculateTo();

// Obtener token JWT inicial para polling
fetchPollingToken().catch(err => console.error('[Polling] Error inicial:', err));

// Polling cada 60s
setInterval(actualizarTasas, 60000);