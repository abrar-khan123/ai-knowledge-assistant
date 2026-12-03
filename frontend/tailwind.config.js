/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,jsx}"],
  theme: {
    extend: {
      colors: {
        ink: {
          950: "#0B0B10",
          900: "#12121A",
          850: "#16161F",
          800: "#1B1B25",
          700: "#262633",
          600: "#3A3A4A",
          500: "#8E8EA3",
          300: "#C4C4D2",
          200: "#E8E8EE",
        },
        gold: {
          300: "#F0DCA0",
          400: "#E6C878",
          500: "#D4A843",
          600: "#B78F2C",
          700: "#8F6E1F",
        },
      },
      fontFamily: {
        sans: [
          "Inter",
          "ui-sans-serif",
          "system-ui",
          "-apple-system",
          "Segoe UI",
          "Roboto",
          "Helvetica Neue",
          "Arial",
          "sans-serif",
        ],
      },
    },
  },
  plugins: [],
};
