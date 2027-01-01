/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      fontFamily: {
        sans: ['"Segoe UI Variable"', '"Segoe UI"', "Inter", "system-ui", "sans-serif"],
      },
      colors: {
        studio: {
          bg: "#090D16",
          card: "rgba(15, 23, 42, 0.72)",
          inner: "rgba(30, 41, 59, 0.65)",
        },
      },
    },
  },
  plugins: [],
};
