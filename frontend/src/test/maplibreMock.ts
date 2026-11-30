/**
 * Test stand-in for src/lib/maplibre. jsdom has no WebGL, so the real map can't run there.
 * The fake map accepts any call (camera, layers, sources) and fires its load events; markers put
 * their element into the map container, so pins rendered through portals are real DOM in tests.
 */
type Handler = (...args: unknown[]) => void;

class FakeMap {
  private handlers = new Map<string, Set<Handler>>();
  private sources = new Map<string, { setData: (data: unknown) => void; data?: unknown }>();
  private layers = new Set<string>();
  private center = { lng: 0, lat: 0 };
  readonly container: HTMLElement;

  constructor(options: { container: HTMLElement }) {
    this.container = options.container;
    queueMicrotask(() => this.fire("style.load"));
    // Unknown methods (flyTo, setSky, setTerrain, ...) are accepted and do nothing.
    return new Proxy(this, {
      get(target, property, receiver) {
        if (property in target) return Reflect.get(target, property, receiver);
        return () => receiver;
      },
    });
  }

  on(type: string, handler: Handler) {
    if (!this.handlers.has(type)) this.handlers.set(type, new Set());
    this.handlers.get(type)!.add(handler);
    return this;
  }
  once(type: string, handler: Handler) {
    return this.on(type, handler);
  }
  off(type: string, handler: Handler) {
    this.handlers.get(type)?.delete(handler);
    return this;
  }
  fire(type: string) {
    this.handlers.get(type)?.forEach((handler) => handler());
  }
  getContainer() {
    return this.container;
  }
  getStyle() {
    return { layers: [] };
  }
  getSource(id: string) {
    return this.sources.get(id);
  }
  addSource(id: string) {
    const source = {
      setData(data: unknown) {
        source.data = data;
      },
      data: undefined as unknown,
    };
    this.sources.set(id, source);
  }
  getLayer(id: string) {
    return this.layers.has(id) ? { id } : undefined;
  }
  addLayer(layer: { id: string }) {
    this.layers.add(layer.id);
  }
  cameraForBounds() {
    return { center: [0, 0], zoom: 12 };
  }
  getCenter() {
    return this.center;
  }
  getZoom() {
    return 2;
  }
  getBearing() {
    return 0;
  }
  isMoving() {
    return false;
  }
}

class FakeMarker {
  private element: HTMLElement;
  constructor(options: { element: HTMLElement }) {
    this.element = options.element;
  }
  setLngLat() {
    return this;
  }
  addTo(map: FakeMap) {
    map.getContainer().appendChild(this.element);
    return this;
  }
  remove() {
    this.element.remove();
    return this;
  }
}

class FakeControl {}

export const maplibre = {
  Map: FakeMap,
  Marker: FakeMarker,
  NavigationControl: FakeControl,
  AttributionControl: FakeControl,
  setWorkerUrl: () => undefined,
};

export const canUseWebGL = () => true;
