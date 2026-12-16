// Índice de bots de prueba, compartido por test-book-finder y test-community-bot-worker.
// Índice de prueba en el formato que escribe scripts/build-bot-index.py (schema 2). No depende del catálogo real,
// que crece cada noche: las expectativas de búsqueda («neil gaiman» → Coraline) son del fixture.
const DP = (asin) => asin; // código de compra estándar: el lector reconstruye la URL con el tag de afiliado
export const manifiesto = {
  schema_version: 2, version: "abc123", total: 10, web: "https://davidportodiaz.com",
  categorias: { adultos: "Adultos", fantasia: "Fantasía", infantil: "Infantil", "misterio-y-thriller": "Misterio y thriller", romance: "Romance", terror: "Terror" },
  portada_bases: ["https://almacen.example/portadas"],
  trozos: [{ ruta: "/recomendaciones/bot-books/00.json", libros: 5 }, { ruta: "/recomendaciones/bot-books/01.json", libros: 5 }],
};
// categorias por posición: 0 adultos, 1 fantasia, 2 infantil, 3 misterio-y-thriller, 4 romance, 5 terror
const L = (i, t, a, s, c, extra = {}) => ({ i, t, a, s, c, u: i, ...extra });
export const trozos = [
  { schema_version: 2, trozo: 0, libros: [
    L("lib-0001", "Coraline", ["Neil Gaiman"], "Una niña descubre una puerta a otro mundo con otra madre.", [1, 2, 5], { u: "coraline", e: 9, f: "2020-05-01", p: { ebook: [599, DP("B0H1X9ZQT8")] }, x: "https://www.amazon.es/dp/8498382378?tag=davidporto-21", o: "0:coraline-9788498382372.webp" }),
    L("isbn-9780000000002", "El método Wilson", ["Neill Wilson"], "Un detective investiga un crimen en Madrid.", [0, 3], { f: "2026-09-01", p: { "tapa-blanda": [1200, DP("8425375045")] }, o: 0 }),
    L("isbn-9780000000003", "Sombras en la niebla", ["Ana Uno"], "Thriller de suspense con un asesino en serie.", [0, 3], { f: "2019-01-01", p: { ebook: [499, DP("B0AAAAAAA1")] }, o: 0 }),
    L("isbn-9780000000004", "La noche del cazador", ["Ana Uno"], "Otro thriller de la misma autora, con intriga y crimen.", [0, 3], { f: "2018-01-01", p: { ebook: [450, DP("B0AAAAAAA2")] }, o: 0 }),
    L("isbn-9780000000005", "El valle de los dragones", ["Luis Dos"], "Fantasía épica con dragones y magia.", [0, 1], { f: "2022-03-01", p: { ebook: [999, DP("B0AAAAAAA3")], "tapa-blanda": [1900, "https://www.amazon.es/dp/8425375099?tag=davidporto-21&linkCode=osi&th=1&psc=1"] }, o: 0 }),
  ] },
  { schema_version: 2, trozo: 1, libros: [
    L("isbn-9780000000006", "Crimen en la costa", ["Eva Tres"], "Thriller policiaco: una inspectora persigue a un asesino.", [0, 3], { f: "2017-01-01", p: { ebook: [699, DP("B0AAAAAAA4")] }, o: 0 }),
    L("isbn-9780000000007", "Un verano contigo", ["Marta Cuatro"], "Romántica sobre un amor de verano.", [0, 4], { f: "2021-06-01", p: { ebook: [799, DP("B0AAAAAAA5")] }, o: 0 }),
    L("isbn-9780000000008", "Amor en tiempos difíciles", ["Pablo Cinco"], "Romántica de época, un amor imposible.", [0, 4], { f: "2016-01-01", p: { "tapa-blanda": [1500, DP("8425375111")] }, o: 0 }),
    L("isbn-9780000000009", "La casa del lago", ["Rosa Seis"], "Terror psicológico con fantasmas.", [0, 5], { e: 16, f: "2015-01-01", p: { ebook: [599, DP("B0AAAAAAA6")] }, o: 0 }),
    L("isbn-9780000000010", "El monstruo del armario", ["Tomás Siete"], "Terror suave para niños, con un monstruo simpático.", [2, 5], { e: 7, f: "2014-01-01", p: { ebook: [399, DP("B0AAAAAAA7")] }, o: 0 }),
  ] },
];
