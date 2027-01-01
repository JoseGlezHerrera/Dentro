const es = {
  lang: "es",
  choose: "Elige un sitio",
  empty: "Todavía no hay ningún sitio.",
  opening: "Abriendo…",
  look: "Arrastra para mirar",
  walk: "Caminar",
  walkHow: "mantén pulsado",
  startTour: "Paseo",
  stopTour: "Parar",
  failed: "No se ha podido abrir este sitio. Comprueba la conexión y vuelve a intentarlo.",
  retry: "Volver a intentarlo",
  closed: "Este enlace ya no funciona. Pídele otro a quien te lo mandó.",
  noLink: "Para entrar hace falta el enlace completo que te mandaron.",
  unsupported: "Este navegador no puede mostrar espacios en 3D. Prueba con otro o actualízalo.",
};
const en: typeof es = {
  lang: "en",
  choose: "Choose a place",
  empty: "There are no places yet.",
  opening: "Opening…",
  look: "Drag to look around",
  walk: "Walk",
  walkHow: "press and hold",
  startTour: "Tour",
  stopTour: "Stop",
  failed: "This place could not be opened. Check your connection and try again.",
  retry: "Try again",
  closed: "This link no longer works. Ask whoever sent it for a new one.",
  noLink: "To come in you need the full link you were sent.",
  unsupported: "This browser cannot show 3D spaces. Try another one or update it.",
};

const asked = new URLSearchParams(location.search).get("lang") ?? navigator.language;
export const text = asked.toLowerCase().startsWith("es") ? es : en;
