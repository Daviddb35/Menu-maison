/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  theme: {
    extend: {
      colors: {
        linen: '#FAF7F2',
        warmborder: '#EAE2D6',
        terracotta: {
          DEFAULT: '#C85A32',
          hover: '#B24B26',
          soft: '#FBF0EC',
        },
        sage: {
          DEFAULT: '#4D7C5D',
          soft: '#EEF5F0',
        },
        amberwarm: {
          DEFAULT: '#D99B26',
          soft: '#FDF6E7',
        },
        charcoal: '#2A2520',
      },
      fontFamily: {
        sans: ['Inter', 'system-ui', '-apple-system', 'Segoe UI', 'sans-serif'],
      },
    },
  },
  plugins: [],
};
