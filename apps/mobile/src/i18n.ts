/** Every word of the app, in both languages. In Spanish it speaks to "ustedes". */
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
const megabytes = (bytes: number): string => String(Math.round(bytes / 1e6));

const es = {
  lang: "es",
  other: { lang: "en", name: "English" },
  back: "Volver",
  offline: "No hay conexión con Dentro. Comprueben la red y vuelvan a intentarlo.",
  strange: "Algo ha fallado por nuestra parte. Vuelvan a intentarlo en un rato.",
  retry: "Volver a intentarlo",
  loading: "Un momento…",

  home: {
    title: "Hay sitios a los que uno quiere volver",
    lead: "Graben la cocina de la abuela, su primer piso o el taller que va a cerrar. Dentro lo convierte en un espacio por el que se puede caminar.",
    start: "Guardar un sitio",
    mine: "Sus sitios",
    how: "Cómo funciona",
    steps: [
      ["Graben", "Un vídeo de uno a tres minutos, caminando despacio por el sitio."],
      ["Esperen", "Un ordenador lo reconstruye en 3D. Tarda alrededor de un cuarto de hora."],
      ["Compartan", "Manden un enlace. Quien lo abra entra desde el navegador, sin instalar nada."],
    ],
    beta: "Dentro está en pruebas: para subir un vídeo hace falta un código de invitación.",
    privacy: "Privacidad",
  },

  make: {
    title: "Guardar un sitio",
    name: "¿Qué sitio es?",
    nameHint: "La cocina de la abuela",
    video: "El vídeo",
    pick: "Elegir un vídeo",
    change: "Elegir otro",
    tips: "Cómo grabarlo para que salga bien",
    tipList: [
      "De día, con todas las luces encendidas y sin nadie en medio.",
      "Caminen despacio y de lado, con el móvil en vertical. Girar parados en el sitio no sirve.",
      "Den dos vueltas: una mirando al frente y otra un poco hacia abajo.",
      "Entre uno y tres minutos, en una sola toma y sin zoom.",
      "Eviten espejos, cristaleras y agua: salen rotos.",
    ],
    code: "Código de invitación",
    before: "Antes de subirlo",
    notices: [
      "En el vídeo se ve el interior del sitio, y quizá caras, fotos o papeles. Aparten lo que no quieran enseñar.",
      "El vídeo pasa por un almacén en la nube y lo procesa el ordenador personal de quien hace Dentro, en su casa.",
      "El vídeo original se borra al terminar. Queda la escena en 3D: nadie puede abrirla hasta que ustedes la compartan, y pueden borrarla cuando quieran.",
    ],
    agree: "Lo entendemos, y tenemos permiso para grabar este sitio",
    send: "Subir el vídeo",
    starting: "Preparando la subida…",
  },

  place: {
    sending: "Subiendo el vídeo",
    stay: "No cierren esta página hasta que termine.",
    sent: (sent: number, total: number) => `${megabytes(sent)} de ${megabytes(total)} MB`,
    waitingNetwork: "Sin conexión. Seguirá solo en cuanto vuelva.",
    cut: "La subida se quedó a medias",
    cutHow: "Elijan el mismo vídeo y seguirá por donde iba.",
    otherVideo: "Ese no es el mismo vídeo. Elijan el que empezaron a subir.",
    queued: "En cola",
    ahead: (count: number) => (count === 0 ? "Es el siguiente." : count === 1 ? "Hay un vídeo delante." : `Hay ${count} vídeos delante.`),
    asleep: "El ordenador que procesa los vídeos está apagado u ocupado. Su vídeo está a salvo y empezará en cuanto quede libre.",
    working: "Reconstruyendo el sitio",
    steps: {
      frames: "Eligiendo los mejores fotogramas",
      cameras: "Averiguando por dónde caminaron",
      train: "Reconstruyendo el espacio",
      publish: "Preparándolo para el móvil",
    } as Record<string, string>,
    patience: "Suele tardar un cuarto de hora. Pueden cerrar esta página y volver más tarde.",
    keep: "La dirección de esta página es la única llave de su sitio. Guárdenla.",
    copyKey: "Copiar la llave",
    copied: "Copiado",
    ready: "Ya pueden entrar",
    enter: "Entrar",
    share: "Compartir",
    shareNotice: "Quien tenga el enlace verá el interior del sitio y las caras y objetos que salgan en él. También podrá reenviarlo.",
    lasts: "El enlace funciona",
    lasting: { "": "siempre", "1": "un día", "7": "una semana", "30": "un mes" } as Record<string, string>,
    create: "De acuerdo, crear el enlace",
    links: "Enlaces abiertos",
    forever: "No caduca",
    until: (date: string) => `Hasta el ${date}`,
    copy: "Copiar",
    send: "Mandar",
    sendText: (title: string) => `Entren en «${title}»:`,
    close: "Cerrar",
    closeSure: "Quien lo tenga dejará de poder entrar. ¿Lo cerramos?",
    failed: "No ha salido bien",
    again: "Grabarlo otra vez",
    remove: "Borrar este sitio",
    removeSure: "Se borrarán la escena y todos sus enlaces, y no se podrán recuperar.",
    removeYes: "Borrar para siempre",
    removeNo: "No borrar",
    removed: "Borrado. Ya no queda nada de este sitio.",
    lost: "Aquí no hay ningún sitio. Puede que lo hayan borrado, o que la dirección esté incompleta.",
    unlist: "Quitarlo de mi lista",
    home: "Ir al inicio",
  },

  privacy: {
    title: "Privacidad",
    intro: "Dentro guarda el interior de casas. Por eso guarda lo menos posible.",
    parts: [
      ["Qué se guarda", "El nombre que le ponen al sitio, la escena en 3D y los enlaces que crean. No hay cuentas, y no se piden ni el nombre ni el correo."],
      ["Qué pasa con el vídeo", "Viaja cifrado a un almacén en la nube y de ahí al ordenador personal de quien hace Dentro, que lo procesa en su casa, en un entorno aislado y sin internet. Al terminar se borra de los dos sitios, haya salido bien o mal. La ubicación y los demás datos ocultos del vídeo no pasan a la escena."],
      ["Quién puede entrar", "Nadie, hasta que crean un enlace. Cada enlace lleva una clave imposible de adivinar, no aparece en los buscadores y pueden cerrarlo en cualquier momento. Quien ya esté dentro puede seguir unos minutos."],
      ["Cómo se borra", "Con el botón «Borrar este sitio». Desaparecen la escena, sus enlaces y todos los archivos. Las subidas que se abandonan se borran solas, un día después o la próxima vez que se encienda ese ordenador."],
      ["Qué no hay", "Ni publicidad, ni cookies, ni estadísticas. Este navegador recuerda sus sitios para enseñárselos al volver; si borran sus datos, solo les quedará la dirección que hayan guardado."],
    ],
  },

  problems: {
    bad_code: () => "Ese código no vale. Revísenlo, o pidan uno nuevo a quien les invitó.",
    full_today: () => "Hoy ya no caben más vídeos. Prueben mañana.",
    full_for_invite: () => "Con este código ya han subido los vídeos de hoy. Prueben mañana.",
    no_room: () => "Ahora mismo no queda espacio para más vídeos. Prueben dentro de unos días.",
    too_heavy: (f) => `El vídeo pesa demasiado${f.most ? `: el máximo son ${megabytes(f.most)} MB` : ""}. Graben uno más corto.`,
    too_short: (f) => `El vídeo dura ${f.seconds ?? "muy pocos"} segundos y no alcanza para ver todo el sitio. Graben entre uno y tres minutos.`,
    too_long: () => "El vídeo dura demasiado. Graben entre uno y tres minutos.",
    too_small: () => "El vídeo tiene muy poca calidad. Suban el original del móvil, no una copia recibida por WhatsApp.",
    too_large: () => "El vídeo tiene más resolución de la que podemos procesar. Graben en 4K o en Full HD.",
    hdr: () => "El vídeo está en HDR. Desactívenlo en los ajustes de la cámara y graben otra vez.",
    not_a_video: () => "Ese archivo no se puede leer como vídeo. Elijan uno grabado con el móvil.",
    too_few_frames: () => "Casi todo el vídeo sale movido. Graben más despacio y con más luz.",
    too_slow: () => "El vídeo tardaba demasiado en procesarse. Prueben con uno más corto.",
    lost: (f) => {
      const where = (f.gaps ?? []).map(([a, b]) => `de ${clock(a)} a ${clock(b)}`).join(", ");
      const share = f.placed && f.total ? `Solo se reconoció el ${Math.round((100 * f.placed) / f.total)} % del recorrido. ` : "";
      return `${share}${where ? `Se perdió ${where}. ` : ""}Graben más despacio, con más luz y sin girar parados en el sitio.`;
    },
    upload_lost: () => "Esa subida ya no se puede continuar. Empiecen de nuevo.",
    invalid: () => "Falta algo o está mal escrito. Revisen el formulario.",
  } as Record<string, Explain>,
  weak: "Ha salido, pero podría quedar mejor.",
};

const en: typeof es = {
  lang: "en",
  other: { lang: "es", name: "Español" },
  back: "Back",
  offline: "Dentro cannot be reached. Check your connection and try again.",
  strange: "Something failed on our side. Try again in a while.",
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
      ["Wait", "A computer rebuilds it in 3D. It takes about a quarter of an hour."],
      ["Share", "Send a link. Whoever opens it walks in from the browser, with nothing to install."],
    ],
    beta: "Dentro is being tested: you need an invite code to send a video.",
    privacy: "Privacy",
  },

  make: {
    title: "Keep a place",
    name: "Which place is it?",
    nameHint: "Grandma's kitchen",
    video: "The video",
    pick: "Choose a video",
    change: "Choose another",
    tips: "How to record it well",
    tipList: [
      "By day, with every light on and nobody in the way.",
      "Walk slowly and sideways, holding the phone upright. Turning on the spot does not work.",
      "Go round twice: once looking ahead and once slightly down.",
      "One to three minutes, in a single take and without zoom.",
      "Avoid mirrors, glass walls and water: they come out broken.",
    ],
    code: "Invite code",
    before: "Before you send it",
    notices: [
      "The video shows the inside of the place, and maybe faces, photos or papers. Put away what you do not want to show.",
      "The video goes through cloud storage and is processed by the personal computer of the person who makes Dentro, at their home.",
      "The original video is deleted when it finishes. What stays is the 3D scene: nobody can open it until you share it, and you can delete it whenever you want.",
    ],
    agree: "We understand, and we have permission to record this place",
    send: "Send the video",
    starting: "Getting ready…",
  },

  place: {
    sending: "Sending the video",
    stay: "Keep this page open until it finishes.",
    sent: (sent, total) => `${megabytes(sent)} of ${megabytes(total)} MB`,
    waitingNetwork: "No connection. It will go on by itself when it is back.",
    cut: "The upload was cut short",
    cutHow: "Choose the same video and it will go on where it was.",
    otherVideo: "That is not the same video. Choose the one you started to send.",
    queued: "In the queue",
    ahead: (count) => (count === 0 ? "It is next." : count === 1 ? "There is one video ahead." : `There are ${count} videos ahead.`),
    asleep: "The computer that processes the videos is off or busy. Your video is safe and will start as soon as it is free.",
    working: "Rebuilding the place",
    steps: {
      frames: "Picking the best frames",
      cameras: "Working out where you walked",
      train: "Rebuilding the space",
      publish: "Getting it ready for phones",
    },
    patience: "It usually takes a quarter of an hour. You can close this page and come back later.",
    keep: "The address of this page is the only key to your place. Keep it.",
    copyKey: "Copy the key",
    copied: "Copied",
    ready: "You can go in",
    enter: "Go in",
    share: "Share",
    shareNotice: "Whoever has the link will see the inside of the place, and any faces and objects in it. They can also pass it on.",
    lasts: "The link works",
    lasting: { "": "for ever", "1": "for a day", "7": "for a week", "30": "for a month" },
    create: "Understood, create the link",
    links: "Open links",
    forever: "Does not expire",
    until: (date) => `Until ${date}`,
    copy: "Copy",
    send: "Send",
    sendText: (title) => `Come into “${title}”:`,
    close: "Close",
    closeSure: "Whoever has it will no longer be able to come in. Close it?",
    failed: "It did not turn out well",
    again: "Record it again",
    remove: "Delete this place",
    removeSure: "The scene and all its links will be deleted, and there is no way back.",
    removeYes: "Delete for ever",
    removeNo: "Do not delete",
    removed: "Deleted. Nothing of this place is left.",
    lost: "There is no place here. It may have been deleted, or the address may be incomplete.",
    unlist: "Take it off my list",
    home: "Go to the start",
  },

  privacy: {
    title: "Privacy",
    intro: "Dentro keeps the inside of homes. That is why it keeps as little as it can.",
    parts: [
      ["What is kept", "The name you give the place, the 3D scene and the links you create. There are no accounts, and nobody asks for your name or email."],
      ["What happens to the video", "It travels encrypted to cloud storage and from there to the personal computer of the person who makes Dentro, which processes it at their home, isolated and with no internet. When it finishes it is deleted from both, whether it went well or not. The location and other hidden data in the video never reach the scene."],
      ["Who can come in", "Nobody, until you create a link. Each link carries a key that cannot be guessed, does not show up in search engines, and can be closed at any time. Whoever is already inside can stay for a few minutes."],
      ["How to delete", "With the “Delete this place” button. The scene, its links and every file go away. Abandoned uploads are deleted on their own, a day later or the next time that computer is on."],
      ["What there is not", "No advertising, no cookies, no statistics. This browser remembers your places to show them when you return; if you clear its data, all you will have left is the address you kept."],
    ],
  },

  problems: {
    bad_code: () => "That code does not work. Check it, or ask whoever invited you for a new one.",
    full_today: () => "There is no room for more videos today. Try tomorrow.",
    full_for_invite: () => "This code has already sent today's videos. Try tomorrow.",
    no_room: () => "There is no space left for more videos right now. Try in a few days.",
    too_heavy: (f) => `The video is too heavy${f.most ? `: ${megabytes(f.most)} MB at most` : ""}. Record a shorter one.`,
    too_short: (f) => `The video lasts ${f.seconds ?? "too few"} seconds, not enough to see the whole place. Record one to three minutes.`,
    too_long: () => "The video is too long. Record one to three minutes.",
    too_small: () => "The quality of the video is too low. Send the original from the phone, not a copy that came through WhatsApp.",
    too_large: () => "The video has more resolution than we can process. Record in 4K or Full HD.",
    hdr: () => "The video is in HDR. Turn it off in the camera settings and record again.",
    not_a_video: () => "That file cannot be read as a video. Choose one recorded with a phone.",
    too_few_frames: () => "Almost all of the video is blurred. Record more slowly and with more light.",
    too_slow: () => "The video was taking too long to process. Try a shorter one.",
    lost: (f) => {
      const where = (f.gaps ?? []).map(([a, b]) => `from ${clock(a)} to ${clock(b)}`).join(", ");
      const share = f.placed && f.total ? `Only ${Math.round((100 * f.placed) / f.total)} % of the walk was recognised. ` : "";
      return `${share}${where ? `It got lost ${where}. ` : ""}Record more slowly, with more light and without turning on the spot.`;
    },
    upload_lost: () => "That upload cannot go on. Start again.",
    invalid: () => "Something is missing or misspelt. Check the form.",
  },
  weak: "It worked, but it could look better.",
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
