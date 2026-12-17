import DefaultTheme from "vitepress/theme";
import LatencyCalculator from "./LatencyCalculator.vue";

export default {
  extends: DefaultTheme,
  enhanceApp({ app }) {
    app.component("LatencyCalculator", LatencyCalculator);
  },
};
