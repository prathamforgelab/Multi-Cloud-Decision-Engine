/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      fontFamily: {
        sans: ['"Inter"', "system-ui", "-apple-system", "sans-serif"],
        mono: ['"JetBrains Mono"', "ui-monospace", "SFMono-Regular", "monospace"],
      },
      colors: {
        canvas: "#F5F7FA",
        surface: "#FFFFFF",
        ink: "#18212F",
        muted: "#5B687A",
        line: "#E1E7EF",
        cobalt: {
          50: "#EEF4FF",
          100: "#DCE8FF",
          600: "#1E4ED8",
          700: "#173FA8",
        },
        teal: {
          50: "#ECFAF7",
          600: "#0D9488",
          700: "#0F766E",
        },
        amber: {
          50: "#FFFBEB",
          600: "#D97706",
          700: "#B45309",
        },
        crimson: {
          50: "#FEF2F2",
          600: "#DC2626",
          700: "#B91C1C",
        },
      },
      borderRadius: {
        panel: "12px",
        control: "10px",
      },
      boxShadow: {
        card: "0 1px 2px 0 rgba(24, 33, 47, 0.04), 0 1px 3px 0 rgba(24, 33, 47, 0.03)",
      },
    },
  },
  plugins: [],
};
