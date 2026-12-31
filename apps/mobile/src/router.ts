import { createRouter, createWebHistory } from "vue-router";

import Home from "./pages/Home.vue";
import Make from "./pages/Make.vue";
import Place from "./pages/Place.vue";
import Privacy from "./pages/Privacy.vue";

export const routes = [
  { path: "/", component: Home },
  { path: "/nuevo", component: Make },
  { path: "/sitio", component: Place },
  { path: "/privacidad", component: Privacy },
  { path: "/:rest(.*)*", redirect: "/" },
];

export const router = createRouter({ history: createWebHistory(), routes, scrollBehavior: () => ({ top: 0 }) });
