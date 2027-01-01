/** Every word of the app, in both languages. In Spanish it speaks to one person, as "tú". */
import { keep, recall } from "./memory.ts";

export interface Facts {
  placed?: number;
  total?: number;
  gaps?: [number, number][];
  seconds?: number;
  width?: number;
  height?: number;
  most?: number;
  again_at?: string;
}
type Explain = (facts: Facts) => string;

const clock = (seconds: number): string => `${Math.floor(seconds / 60)}:${String(Math.floor(seconds % 60)).padStart(2, "0")}`;
/** The three longest, in the order they happened. Nobody takes in a longer list. */
const worst = (gaps: [number, number][] = []): [number, number][] =>
  [...gaps].sort(([a, b], [c, d]) => d - c - (b - a)).slice(0, 3).sort(([a], [b]) => a - b);
const megabytes = (bytes: number): string => String(Math.round(bytes / 1e6));

/** What Google asks to be linked wherever its technology is announced. */
const GOOGLE = (terms: string, privacy: string, lang: string): [string, string][] => [
  [terms, `https://policies.google.com/terms?hl=${lang}`],
  [privacy, `https://policies.google.com/privacy?hl=${lang}`],
];

const es = {
  lang: "es",
  other: { lang: "en", name: "English" },
  back: "Volver",
  offline: "No se puede conectar con Dentro. Comprueba tu conexión a internet y vuelve a intentarlo.",
  strange: "Ha habido un fallo en Dentro. Vuelve a intentarlo en unos minutos.",
  retry: "Volver a intentarlo",
  loading: "Un momento…",

  home: {
    title: "Hay sitios a los que uno quiere volver",
    lead: "Graba la cocina de tu abuela, tu primer piso o el taller que va a cerrar. Dentro lo convierte en un espacio por el que puedes caminar.",
    start: "Guardar un sitio",
    mine: "Tus sitios",
    how: "Cómo funciona",
    steps: [
      ["Graba", "Haz un vídeo de uno a tres minutos caminando despacio por el sitio."],
      ["Espera", "Un ordenador convierte el vídeo en un espacio en 3D. Suele tardar entre 15 y 20 minutos."],
      ["Comparte", "Manda un enlace. Quien lo abra entra desde el navegador, sin instalar nada."],
    ],
    beta: "Dentro está en pruebas: para subir un vídeo necesitas un código de invitación.",
    privacy: "Privacidad",
  },

  make: {
    title: "Guardar un sitio",
    name: "Nombre del sitio",
    nameHint: "La cocina de la abuela",
    video: "El vídeo",
    pick: "Elegir un vídeo",
    change: "Elegir otro",
    tips: "Cómo grabarlo para que salga bien",
    tipList: [
      "De día, con todas las luces encendidas y sin nadie en medio.",
      "Camina despacio y de lado, con el móvil en vertical. Girar sin desplazarte no sirve.",
      "Da tres vueltas: una apuntando al frente, otra un poco hacia abajo y otra un poco hacia arriba.",
      "Entre uno y tres minutos, en una sola toma y sin zoom.",
      "Evita los espejos, las cristaleras y el agua: en 3D salen deformados.",
    ],
    code: "Código de invitación",
    before: "Antes de subirlo",
    notices: [
      "En el vídeo se verá el interior del sitio y todo lo que haya en él: caras, fotos, papeles… Aparta lo que no quieras enseñar.",
      "El vídeo se sube a la nube y lo procesa el ordenador personal de quien desarrolla Dentro, en su casa.",
      "Al terminar, el vídeo subido se borra y solo queda el sitio en 3D. No se comparte con nadie hasta que crees un enlace, y puedes borrarlo cuando quieras.",
    ],
    agree: "Lo entiendo, y tengo permiso para grabar este sitio",
    send: "Subir el vídeo",
    starting: "Preparando la subida…",
  },

  /** What only the Android app says. */
  app: {
    record: "Grabar el sitio",
    google: "Para saber qué te falta por grabar, esta aplicación usa Servicios de Google Play para RA (ARCore), que proporciona Google y se rige por sus condiciones y su política de privacidad.",
    googleMore: "Más información",
    again: "Grabarlo otra vez",
    another: "Grabar otro",
    pick: "Usar un vídeo que ya tengo",
    copying: "Preparando el vídeo…",
    taken: (seconds: number, bytes: number) => `Vídeo de ${clock(seconds)}, ${megabytes(bytes)} MB`,
    unsent: "Este vídeo está sin subir. Puedes subirlo ahora o grabar otro.",
    goes: "La app borrará este vídeo cuando el sitio esté listo. Si quieres conservarlo, guarda una copia.",
    save: "Guardar una copia en la galería",
    saved: "Copia guardada en la galería",
    discard: "Borrar este vídeo",
    discardSure: "Se borrará de la app y no se podrá recuperar.",
    discardYes: "Borrarlo",
    left: "Sitio borrado. La app aún guarda un vídeo sin usar. Si es el de este sitio y ya no lo quieres, bórralo también.",
    see: "Ver el vídeo",
    doubts: {
      fast: "En parte del vídeo ibas muy deprisa, y ahí la imagen puede salir borrosa. Si puedes, grábalo otra vez más despacio.",
      dark: "Había muy poca luz. Si puedes, grábalo otra vez de día o con todas las luces encendidas.",
      bare: "En buena parte del vídeo solo se ve pared. Si puedes, grábalo otra vez desde más lejos.",
    },
    mobileData: (bytes: number) => `Esta conexión gasta datos móviles. Subir el vídeo consumirá unos ${megabytes(bytes)} MB.`,
    now: "Subirlo ahora",
    later: "Esperar a tener wifi",
    waiting: "Se subirá cuando el móvil se conecte a una wifi",
    leave: "El vídeo se subirá aunque salgas de la app.",
    patience: "Suele tardar entre 15 y 20 minutos. Puedes salir de la app.",
    tells: "El móvil te avisará cuando el sitio esté listo.",
    silent: "Vuelve más tarde para ver si el sitio está listo. Si prefieres que el móvil te avise, permite las notificaciones de Dentro en los ajustes.",
    keep: "La llave es una dirección secreta que sirve para abrir, compartir y borrar tu sitio desde otro móvil, o si pierdes el tuyo. Guárdala bien y no se la des a nadie.",
    elsewhere: "El vídeo de este sitio no está en el móvil. Continúa la subida desde donde la empezaste, o borra el sitio y grábalo otra vez.",
  },

  place: {
    sending: "Subiendo el vídeo",
    stay: "No cierres esta página hasta que termine.",
    sent: (sent: number, total: number) => `${megabytes(sent)} de ${megabytes(total)} MB`,
    waitingNetwork: "Sin conexión. La subida continuará sola cuando vuelva.",
    cut: "La subida se ha interrumpido",
    cutHow: "Elige el mismo vídeo y la subida continuará donde se quedó.",
    otherVideo: "Ese no es el mismo vídeo. Elige el que empezaste a subir.",
    queued: "En cola",
    ahead: (count: number) => (count === 0 ? "Tu vídeo es el siguiente." : count === 1 ? "Hay un vídeo antes que el tuyo." : `Hay ${count} vídeos antes que el tuyo.`),
    asleep: "El ordenador que procesa los vídeos está apagado u ocupado. Tu vídeo ya está subido y se procesará en cuanto vuelva a estar disponible.",
    working: "Reconstruyendo el sitio",
    steps: {
      frames: "Eligiendo las imágenes más nítidas del vídeo",
      cameras: "Calculando por dónde caminaste",
      train: "Creando el espacio en 3D",
      publish: "Preparando el sitio para que se abra rápido",
    } as Record<string, string>,
    patience: "Suele tardar entre 15 y 20 minutos. Puedes cerrar esta página y volver más tarde.",
    keep: "La dirección de esta página es la llave de tu sitio: sirve para abrirlo, compartirlo y borrarlo. Guárdala bien y no se la des a nadie.",
    copyKey: "Copiar la llave",
    copied: "Copiado",
    ready: "Ya puedes entrar",
    enter: "Entrar",
    share: "Compartir",
    shareNotice: "Quien tenga el enlace verá el interior del sitio y las caras y objetos que salgan en él. También podrá reenviarlo.",
    lasts: "El enlace funcionará",
    lasting: { "": "hasta que lo desactives", "1": "un día", "7": "una semana", "30": "un mes" } as Record<string, string>,
    create: "De acuerdo, crear el enlace",
    links: "Enlaces activos",
    forever: "No caduca",
    until: (date: string) => `Hasta el ${date}`,
    copy: "Copiar",
    send: "Mandar",
    sendText: (title: string) => `Entra en «${title}»:`,
    close: "Desactivar",
    closeSure: "Nadie podrá volver a entrar con este enlace. ¿Quieres desactivarlo?",
    failed: "No ha salido bien",
    again: "Grabarlo otra vez",
    remove: "Borrar este sitio",
    removeSure: "Se borrarán el sitio en 3D y todos sus enlaces, y no se podrán recuperar.",
    removeYes: "Borrar para siempre",
    removeNo: "No borrar",
    removed: "Borrado. Ya no queda nada de este sitio.",
    lost: "No se encuentra este sitio. Puede que se haya borrado o que la dirección esté incompleta.",
    unlist: "Quitarlo de mi lista",
    home: "Ir al inicio",
  },

  privacy: {
    title: "Privacidad",
    intro: "Dentro guarda el interior de casas. Por eso guarda lo menos posible.",
    parts: [
      ["Qué se guarda", "El nombre que le pones al sitio, el espacio en 3D y los enlaces que creas. No hay cuentas, y no se te pide ni el nombre ni el correo."],
      ["Qué pasa con el vídeo", "Viaja cifrado a un almacén en la nube y de ahí al ordenador personal de quien desarrolla Dentro, que lo procesa en su casa, en un entorno aislado y sin internet. Al terminar se borra de la nube y del ordenador, haya salido bien o mal. La ubicación y los demás datos ocultos del vídeo no pasan al espacio en 3D."],
      ["Qué hace la app de Android", "Solo pide permiso para la cámara y, si quieres, para avisarte. No graba sonido ni usa la ubicación. Lo que grabas se guarda en una carpeta que solo la app puede leer, y se borra del móvil cuando el sitio está listo."],
      ["Cómo sabe qué te falta por grabar", "En los móviles que lo permiten, la app usa Servicios de Google Play para RA (ARCore), que proporciona Google y se rige por sus Condiciones del Servicio y su Política de Privacidad. Con la cámara y los sensores calcula dónde estás y a qué distancia está lo que te rodea. Dentro no guarda ni envía esos datos: dejan de existir al terminar la grabación.", GOOGLE("Condiciones del Servicio de Google", "Política de Privacidad de Google", "es")],
      ["Quién puede entrar", "Nadie, hasta que crees un enlace. Cada enlace lleva una clave imposible de adivinar, no aparece en los buscadores y puedes desactivarlo en cualquier momento. Quien ya esté dentro podrá seguir unos minutos."],
      ["Cómo se borra", "Con el botón «Borrar este sitio». Se borran el espacio en 3D, sus enlaces y todos los archivos. Las subidas sin terminar se borran solas un día después, o la próxima vez que se encienda el ordenador que procesa los vídeos."],
      ["Qué no hay", "Ni publicidad, ni cookies, ni estadísticas. La lista de tus sitios se guarda solo en tu móvil o en tu navegador. Si borras esos datos, necesitarás la llave de cada sitio para volver a abrirlo."],
    ] as [string, string, [string, string][]?][],
  },

  problems: {
    bad_code: () => "Ese código no es válido. Revísalo o pídele otro a quien te invitó.",
    full_today: () => "Hoy ya se ha alcanzado el máximo de vídeos. Vuelve a intentarlo mañana.",
    full_for_invite: () => "Este código ya ha alcanzado su máximo de vídeos por hoy. Vuelve a intentarlo mañana.",
    no_room: () => "Ahora mismo Dentro no tiene espacio para más vídeos. Vuelve a intentarlo en unos días.",
    too_heavy: (f) => `El vídeo ocupa demasiado${f.most ? `: el máximo son ${megabytes(f.most)} MB` : ""}. Graba uno más corto.`,
    too_short: (f) => `El vídeo dura ${f.seconds ?? "muy pocos"} segundos, muy poco para ver todo el sitio. Graba entre uno y tres minutos.`,
    too_long: () => "El vídeo dura demasiado. Graba entre uno y tres minutos.",
    too_small: () => "El vídeo tiene muy poca resolución. Sube el original, no una copia recibida por WhatsApp.",
    too_large: () => "El vídeo tiene más resolución de la que podemos procesar. Graba en 4K o en Full HD.",
    hdr: () => "El vídeo está en HDR. Desactívalo en los ajustes de la cámara y graba otra vez.",
    not_a_video: () => "Ese archivo no se puede leer como vídeo. Elige uno grabado con el móvil.",
    too_few_frames: () => "Casi todo el vídeo está borroso. Graba más despacio y con más luz.",
    too_slow: () => "El vídeo ha tardado demasiado en procesarse. Prueba con uno más corto.",
    lost: (f) => {
      const where = worst(f.gaps).map(([a, b]) => (clock(a) === clock(b) ? `en ${clock(a)}` : `de ${clock(a)} a ${clock(b)}`)).join(", ");
      const share = f.placed && f.total ? `Solo se reconoció el ${Math.round((100 * f.placed) / f.total)} % del recorrido. ` : "";
      return `${share}${where ? `Donde peor se reconoció fue ${where}. ` : ""}Graba más despacio, con más luz y caminando, sin girar en un mismo punto.`;
    },
    still: () => "El vídeo se grabó desde un mismo punto, y así no se puede calcular a qué distancia está cada cosa. Grábalo otra vez caminando de lado, como si rodearas una mesa grande.",
    upload_lost: () => "Esta subida ya no se puede continuar. Empieza una nueva.",
    no_camera: () => "Sin permiso para usar la cámara no se puede grabar. Puedes darlo en los ajustes del móvil: Aplicaciones, Dentro, Permisos.",
    not_saved: () => "No se ha podido guardar la copia en la galería.",
    no_space: () => "No hay espacio suficiente en el móvil para preparar el vídeo. Libera espacio y vuelve a intentarlo.",
    invalid: () => "Falta algún dato o hay alguno mal escrito. Revísalos y vuelve a intentarlo.",
  } as Record<string, Explain>,
  weak: "El sitio está listo, pero podría quedar mejor.",
};

const en: typeof es = {
  lang: "en",
  other: { lang: "es", name: "Español" },
  back: "Back",
  offline: "Dentro cannot be reached. Check your connection and try again.",
  strange: "Something failed in Dentro. Try again in a few minutes.",
  retry: "Try again",
  loading: "One moment…",

  home: {
    title: "There are places you want to go back to",
    lead: "Record your grandmother's kitchen, your first flat or the workshop about to close. Dentro turns it into a space you can walk around.",
    start: "Keep a place",
    mine: "Your places",
    how: "How it works",
    steps: [
      ["Record", "A video of one to three minutes, walking slowly around the place."],
      ["Wait", "A computer turns the video into a 3D space. It usually takes 15 to 20 minutes."],
      ["Share", "Send a link. Whoever opens it walks in from the browser, with nothing to install."],
    ],
    beta: "Dentro is being tested: you need an invite code to send a video.",
    privacy: "Privacy",
  },

  make: {
    title: "Keep a place",
    name: "Name of the place",
    nameHint: "Grandma's kitchen",
    video: "The video",
    pick: "Choose a video",
    change: "Choose another",
    tips: "How to record it well",
    tipList: [
      "By day, with every light on and nobody in the way.",
      "Walk slowly and sideways, holding the phone upright. Turning on the spot does not work.",
      "Go round three times: once pointing straight ahead, once slightly down and once slightly up.",
      "One to three minutes, in a single take and without zoom.",
      "Avoid mirrors, glass walls and water: they come out distorted in 3D.",
    ],
    code: "Invite code",
    before: "Before you send it",
    notices: [
      "The video will show the inside of the place and everything in it: faces, photos, papers… Put away what you do not want to show.",
      "The video goes through cloud storage and is processed by the personal computer of the person who makes Dentro, at their home.",
      "When it finishes, the uploaded video is deleted and only the 3D place stays. It is shared with nobody until you create a link, and you can delete it whenever you want.",
    ],
    agree: "I understand, and I have permission to record this place",
    send: "Send the video",
    starting: "Getting ready…",
  },

  app: {
    record: "Record the place",
    google: "To know what is left to record, this application runs on Google Play Services for AR (ARCore), which is provided by Google and governed by its terms and the Google Privacy Policy.",
    googleMore: "More about it",
    again: "Record it again",
    another: "Record another",
    pick: "Use a video you already have",
    copying: "Getting the video ready…",
    taken: (seconds, bytes) => `Video of ${clock(seconds)}, ${megabytes(bytes)} MB`,
    unsent: "This video has not been sent. You can send it now or record another.",
    goes: "The app will delete this video when the place is ready. If you want to keep it, save a copy.",
    save: "Save a copy in the gallery",
    saved: "Copy saved in the gallery",
    discard: "Delete this video",
    discardSure: "It will be deleted from the app, and there is no getting it back.",
    discardYes: "Delete it",
    left: "Place deleted. The app still keeps an unused video. If it is the one of this place and you no longer want it, delete it too.",
    see: "See the video",
    doubts: {
      fast: "Part of the video was recorded in a hurry and may come out blurred. If you can, do it again more slowly.",
      dark: "There was very little light. If you can, do it again by day or with every light on.",
      bare: "For a good part of the video only wall can be seen. If you can, do it again from further away.",
    },
    mobileData: (bytes) => `This connection uses mobile data. Sending the video will take about ${megabytes(bytes)} MB.`,
    now: "Send it now",
    later: "Wait for wifi",
    waiting: "It will be sent when the phone connects to wifi",
    leave: "The video will upload even if you leave the app.",
    patience: "It usually takes 15 to 20 minutes. You can leave the app.",
    tells: "Your phone will tell you when the place is ready.",
    silent: "Come back later to see if the place is ready. If you would rather be told, allow Dentro's notifications in the settings.",
    keep: "The key is a secret address for opening, sharing and deleting your place from another phone, or if you lose yours. Keep it safe and give it to nobody.",
    elsewhere: "The video of this place is not on the phone. Go on with the upload from where you started it, or delete the place and record it again.",
  },

  place: {
    sending: "Sending the video",
    stay: "Keep this page open until it finishes.",
    sent: (sent, total) => `${megabytes(sent)} of ${megabytes(total)} MB`,
    waitingNetwork: "No connection. The upload will go on by itself when it is back.",
    cut: "The upload was cut short",
    cutHow: "Choose the same video and it will go on where it was.",
    otherVideo: "That is not the same video. Choose the one you started to send.",
    queued: "In the queue",
    ahead: (count) => (count === 0 ? "Your video is next." : count === 1 ? "There is one video before yours." : `There are ${count} videos before yours.`),
    asleep: "The computer that processes the videos is off or busy. Your video is already uploaded and will be processed as soon as it is available again.",
    working: "Rebuilding the place",
    steps: {
      frames: "Picking the sharpest pictures of the video",
      cameras: "Working out where you walked",
      train: "Creating the 3D space",
      publish: "Getting the place ready to open fast",
    },
    patience: "It usually takes 15 to 20 minutes. You can close this page and come back later.",
    keep: "The address of this page is the key to your place: it opens, shares and deletes it. Keep it safe and give it to nobody.",
    copyKey: "Copy the key",
    copied: "Copied",
    ready: "You can go in",
    enter: "Go in",
    share: "Share",
    shareNotice: "Whoever has the link will see the inside of the place, and any faces and objects in it. They can also pass it on.",
    lasts: "The link will work",
    lasting: { "": "until you turn it off", "1": "for a day", "7": "for a week", "30": "for a month" },
    create: "Understood, create the link",
    links: "Active links",
    forever: "Does not expire",
    until: (date) => `Until ${date}`,
    copy: "Copy",
    send: "Send",
    sendText: (title) => `Come into “${title}”:`,
    close: "Turn off",
    closeSure: "Nobody will be able to come in again with this link. Turn it off?",
    failed: "It did not turn out well",
    again: "Record it again",
    remove: "Delete this place",
    removeSure: "The 3D place and all its links will be deleted, and there is no way back.",
    removeYes: "Delete for ever",
    removeNo: "Do not delete",
    removed: "Deleted. Nothing of this place is left.",
    lost: "This place cannot be found. It may have been deleted, or the address may be incomplete.",
    unlist: "Take it off my list",
    home: "Go to the start",
  },

  privacy: {
    title: "Privacy",
    intro: "Dentro keeps the inside of homes. That is why it keeps as little as it can.",
    parts: [
      ["What is kept", "The name you give the place, the 3D space and the links you create. There are no accounts, and nobody asks for your name or email."],
      ["What happens to the video", "It travels encrypted to cloud storage and from there to the personal computer of the person who makes Dentro, which processes it at their home, isolated and with no internet. When it finishes it is deleted from the cloud and from the computer, whether it went well or not. The location and other hidden data in the video never reach the 3D space."],
      ["What the Android app does", "It only asks for the camera and, if you want, to notify you. It records no sound and does not use your location. What you record stays in a folder only the app can read, and is deleted from the phone as soon as the place is ready."],
      ["How it knows what is left to record", "On phones that allow it, this application runs on Google Play Services for AR (ARCore), which is provided by Google and governed by the Google Terms of Service and the Google Privacy Policy. With the camera and the sensors it works out where you are and how far things are. Dentro neither keeps nor sends any of that: it is gone when the recording ends.", GOOGLE("Google Terms of Service", "Google Privacy Policy", "en")],
      ["Who can come in", "Nobody, until you create a link. Each link carries a key that cannot be guessed, does not show up in search engines, and can be turned off at any time. Whoever is already inside can stay for a few minutes."],
      ["How to delete", "With the “Delete this place” button. The 3D space, its links and every file are deleted. Unfinished uploads are deleted on their own a day later, or the next time the computer that processes the videos is on."],
      ["What there is not", "No advertising, no cookies, no statistics. The list of your places is kept only on your phone or in your browser. If you clear that data, you will need the key of each place to open it again."],
    ] as [string, string, [string, string][]?][],
  },

  problems: {
    bad_code: () => "That code does not work. Check it, or ask whoever invited you for a new one.",
    full_today: () => "Today's maximum of videos has been reached. Try again tomorrow.",
    full_for_invite: () => "This code has reached its maximum of videos for today. Try again tomorrow.",
    no_room: () => "Dentro has no space for more videos right now. Try again in a few days.",
    too_heavy: (f) => `The video is too heavy${f.most ? `: ${megabytes(f.most)} MB at most` : ""}. Record a shorter one.`,
    too_short: (f) => `The video lasts ${f.seconds ?? "too few"} seconds, not enough to see the whole place. Record one to three minutes.`,
    too_long: () => "The video is too long. Record one to three minutes.",
    too_small: () => "The resolution of the video is too low. Send the original, not a copy that came through WhatsApp.",
    too_large: () => "The video has more resolution than we can process. Record in 4K or Full HD.",
    hdr: () => "The video is in HDR. Turn it off in the camera settings and record again.",
    not_a_video: () => "That file cannot be read as a video. Choose one recorded with a phone.",
    too_few_frames: () => "Almost all of the video is blurred. Record more slowly and with more light.",
    too_slow: () => "The video was taking too long to process. Try a shorter one.",
    lost: (f) => {
      const where = worst(f.gaps).map(([a, b]) => (clock(a) === clock(b) ? `at ${clock(a)}` : `from ${clock(a)} to ${clock(b)}`)).join(", ");
      const share = f.placed && f.total ? `Only ${Math.round((100 * f.placed) / f.total)} % of the walk was recognised. ` : "";
      return `${share}${where ? `It was recognised worst ${where}. ` : ""}Record more slowly, with more light and walking, not turning on one spot.`;
    },
    still: () => "The video was recorded from a single spot, and that way there is no telling how far away anything is. Record it again walking sideways, as if you were going round a large table.",
    upload_lost: () => "That upload cannot go on. Start again.",
    no_camera: () => "Without permission for the camera there is no way to record. You can give it in the phone's settings: Apps, Dentro, Permissions.",
    not_saved: () => "The copy could not be saved in the gallery.",
    no_space: () => "There is not enough space on the phone to get the video ready. Free up some space and try again.",
    invalid: () => "Something is missing or misspelt. Check it and try again.",
  },
  weak: "The place is ready, but it could look better.",
};

export const languages = { es, en };

function preferred(): string {
  const asked = new URLSearchParams(location.search).get("lang") ?? recall("lang");
  return asked ?? navigator.language;
}

export const text = preferred().toLowerCase().startsWith("es") ? es : en;

export function speak(lang: string): void {
  keep("lang", lang);
  const url = new URL(location.href);
  url.searchParams.delete("lang");
  if (url.href === location.href) location.reload();
  else location.replace(url);
}

export function explain(code: string, facts: Facts = {}): string {
  if (code === "offline") return text.offline;
  return text.problems[code]?.(facts) ?? text.strange;
}

export const day = (date: string): string =>
  new Date(date).toLocaleDateString(text.lang, { day: "numeric", month: "long", year: "numeric" });
