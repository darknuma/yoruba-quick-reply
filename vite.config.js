// /api/telegram must come first: Vite uses the first matching prefix.
export default {server:{proxy:{'/api/telegram':'http://127.0.0.1:8766','/api':'http://127.0.0.1:8765'}}};
