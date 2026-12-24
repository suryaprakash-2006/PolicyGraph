/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  theme: {
    extend: {
      colors: {
        navy: {
          950: "#040A18",
          900: "#0B1F3A",
          800: "#0F2744",
          700: "#17365D",
          600: "#1F497D",
        },
        midnight: {
          950: "#030712",
          900: "#050D1E",
          850: "#071329",
          800: "#0A1B36",
          700: "#10284E",
        },
        cyanx: {
          300: "#67E8F9",
          400: "#22D3EE",
          500: "#06B6D4",
          600: "#0891B2",
        },
        tealx: {
          600: "#0D9488",
          700: "#0F766E",
        },
        canvas: "#F4F7FA",
      },
      fontFamily: {
        sans: [
          "Inter",
          "system-ui",
          "-apple-system",
          "BlinkMacSystemFont",
          "Segoe UI",
          "Roboto",
          "sans-serif",
        ],
        display: [
          "Space Grotesk",
          "Inter",
          "system-ui",
          "sans-serif",
        ],
        mono: [
          "JetBrains Mono",
          "ui-monospace",
          "SFMono-Regular",
          "Menlo",
          "monospace",
        ],
      },
      keyframes: {
        "pipeline-pulse": {
          "0%": { transform: "translateX(-100%)", opacity: "0" },
          "25%": { opacity: "1" },
          "75%": { opacity: "1" },
          "100%": { transform: "translateX(220%)", opacity: "0" },
        },
        "soft-drift": {
          "0%, 100%": { transform: "translateY(0px)" },
          "50%": { transform: "translateY(-6px)" },
        },
      },
      animation: {
        "pipeline-pulse": "pipeline-pulse 2.6s ease-in-out infinite",
        "soft-drift": "soft-drift 6s ease-in-out infinite",
      },
    },
  },
  plugins: [],
};
