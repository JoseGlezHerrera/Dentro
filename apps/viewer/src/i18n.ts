const es = {
  lang: "es",
  choose: "Elijan un sitio",
  empty: "Todavía no hay ningún sitio.",
  opening: "Abriendo…",
  look: "Arrastren para mirar",
  walk: "Caminar",
  walkHow: "mantengan pulsado",
  startTour: "Paseo",
  stopTour: "Parar",
  failed: "No se ha podido abrir este sitio. Comprueben la conexión y vuelvan a intentarlo.",
  retry: "Volver a intentarlo",
  closed: "Este enlace ya no funciona. Pidan otro a quien se lo mandó.",
  noLink: "Para entrar hace falta el enlace completo que les mandaron.",
  unsupported: "Este navegador no puede mostrar espacios en 3D. Prueben con otro o actualícenlo.",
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
