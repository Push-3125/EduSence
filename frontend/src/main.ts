import { createApp } from 'vue';
import { createPinia } from 'pinia';
import { VueQueryPlugin } from '@tanstack/vue-query';
import App from './App.vue';
import router from './router';
import { queryClient } from './lib/queryClient';
import { initAppearance } from './lib/appearance';
import './index.css';
import 'katex/dist/katex.min.css';

initAppearance();

const app = createApp(App);
const pinia = createPinia();

app.use(pinia);
app.use(router);
app.use(VueQueryPlugin, { queryClient });

app.mount('#root');
