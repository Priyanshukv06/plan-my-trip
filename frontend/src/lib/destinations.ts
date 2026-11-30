/** Starting points on the landing globe. Each one fills the trip form with a ready prompt. */
export interface Destination {
  id: string;
  name: string;
  country: string;
  lng: number;
  lat: number;
  prompt: string;
  /** Wikipedia article of its most famous sight; its lead photo becomes the postcard. */
  landmark: string;
  /** Camera when the globe dives in: chosen to show terrain or skyline at its best. */
  view: { zoom: number; pitch: number; bearing: number };
}

export const DESTINATIONS: Destination[] = [
  {
    id: "kyoto",
    landmark: "Kinkaku-ji",
    name: "Kyoto",
    country: "Japan",
    lng: 135.7681,
    lat: 35.0116,
    prompt: "Kyoto in autumn with my parents, temples and quiet gardens",
    view: { zoom: 13.2, pitch: 62, bearing: 20 },
  },
  {
    id: "lisbon",
    landmark: "Belém Tower",
    name: "Lisbon",
    country: "Portugal",
    lng: -9.1393,
    lat: 38.7223,
    prompt: "Four slow days in Lisbon: viewpoints, tiled streets and seafood",
    view: { zoom: 14.6, pitch: 64, bearing: -35 },
  },
  {
    id: "cape-town",
    landmark: "Table Mountain",
    name: "Cape Town",
    country: "South Africa",
    lng: 18.4241,
    lat: -33.9249,
    prompt: "A week in Cape Town with hikes, wine country and the penguins at Boulders Beach",
    view: { zoom: 12.2, pitch: 68, bearing: 160 },
  },
  {
    id: "cusco",
    landmark: "Machu Picchu",
    name: "Cusco",
    country: "Peru",
    lng: -71.9675,
    lat: -13.532,
    prompt: "Cusco and the Sacred Valley over five days, acclimatising before Machu Picchu",
    view: { zoom: 12.6, pitch: 66, bearing: 40 },
  },
  {
    id: "reykjavik",
    landmark: "Hallgrímskirkja",
    name: "Reykjavík",
    country: "Iceland",
    lng: -21.9426,
    lat: 64.1466,
    prompt: "Reykjavík and the Golden Circle in winter, hoping for northern lights",
    view: { zoom: 12.8, pitch: 60, bearing: -20 },
  },
  {
    id: "udaipur",
    landmark: "City Palace, Udaipur",
    name: "Udaipur",
    country: "India",
    lng: 73.6833,
    lat: 24.5764,
    prompt: "Three romantic days in Udaipur: lake palaces, rooftop dinners and old-city walks",
    view: { zoom: 14, pitch: 62, bearing: 15 },
  },
  {
    id: "hanoi",
    landmark: "Temple of Literature, Hanoi",
    name: "Hanoi",
    country: "Vietnam",
    lng: 105.8542,
    lat: 21.0285,
    prompt: "A food-first long weekend in Hanoi's Old Quarter on a tight budget",
    view: { zoom: 14.8, pitch: 60, bearing: -10 },
  },
  {
    id: "queenstown",
    landmark: "Queenstown, New Zealand",
    name: "Queenstown",
    country: "New Zealand",
    lng: 168.6626,
    lat: -45.0312,
    prompt: "Queenstown for adventurous friends: bungy, lake cruises and a day at Milford Sound",
    view: { zoom: 11.8, pitch: 70, bearing: -60 },
  },
  {
    id: "mexico-city",
    landmark: "Palacio de Bellas Artes",
    name: "Mexico City",
    country: "Mexico",
    lng: -99.1332,
    lat: 19.4326,
    prompt: "Mexico City for art lovers: murals, museums and market breakfasts",
    view: { zoom: 13.6, pitch: 60, bearing: 30 },
  },
  {
    id: "istanbul",
    landmark: "Hagia Sophia",
    name: "Istanbul",
    country: "Türkiye",
    lng: 28.9784,
    lat: 41.0082,
    prompt: "Istanbul in four days: both sides of the Bosphorus, bazaars and hammams",
    view: { zoom: 13.4, pitch: 62, bearing: -25 },
  },
];
