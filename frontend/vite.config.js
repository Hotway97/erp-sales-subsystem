export default {
  server: {
    proxy: { "/api": process.env.ERP_PROXY || "http://127.0.0.1:8000" },
  },
};
