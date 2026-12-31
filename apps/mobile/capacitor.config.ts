import type { CapacitorConfig } from "@capacitor/cli";

export default {
  appId: "io.github.joseglezherrera.dentro",
  appName: "Dentro",
  webDir: "dist",
  backgroundColor: "#15110e",
  /** What the pages and the app tell each other includes the keys of the places: it does not go to the phone's log. */
  loggingBehavior: "none",
  plugins: {
    /** The service the app works with. DENTRO_SITE points it at another one, such as http://localhost:8000. */
    Phone: { site: process.env.DENTRO_SITE ?? "https://pasen-dentro.vercel.app" },
    SystemBars: { style: "DARK", insetsHandling: "css", initialViewportFitValueHint: "cover" },
  },
} satisfies CapacitorConfig;
