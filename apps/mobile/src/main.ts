import { createApp } from "vue";

import App from "./App.vue";
import { text } from "./i18n.ts";
import { findPhone } from "./phone.ts";
import { router } from "./router.ts";
import "./style.css";

document.documentElement.lang = text.lang;
await findPhone();
createApp(App).use(router).mount("#app");
