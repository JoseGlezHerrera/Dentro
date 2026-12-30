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
  failed: "No se ha podido abrir este sitio. Comprueben la conexión y recarguen la página.",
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
  failed: "This place could not be opened. Check your connection and reload the page.",
  unsupported: "This browser cannot show 3D spaces. Try another one or update it.",
};

const asked = new URLSearchParams(location.search).get("lang") ?? navigator.language;
export const text = asked.toLowerCase().startsWith("es") ? es : en;
