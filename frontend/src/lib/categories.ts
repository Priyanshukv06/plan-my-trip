import {
  BedDouble,
  Landmark,
  MapPin,
  Palette,
  ShoppingBag,
  Ticket,
  TrainFront,
  Trees,
  UtensilsCrossed,
  Wine,
  type LucideIcon,
} from "lucide-react";
import type { Stop } from "../api/client";

/** Label, icon and colour for each stop category (the colour tints the stop's badge). */
export const CATEGORIES: Record<Stop["category"], { label: string; icon: LucideIcon; color: string }> = {
  sight: { label: "Sight", icon: Landmark, color: "#2f6bf0" },
  culture: { label: "Culture", icon: Palette, color: "#8a5cff" },
  food: { label: "Food & drink", icon: UtensilsCrossed, color: "#e5421f" },
  nature: { label: "Outdoors", icon: Trees, color: "#1a8a4a" },
  activity: { label: "Activity", icon: Ticket, color: "#d63384" },
  shopping: { label: "Shopping", icon: ShoppingBag, color: "#a86400" },
  nightlife: { label: "Nightlife", icon: Wine, color: "#6d4aff" },
  transport: { label: "Transport", icon: TrainFront, color: "#00877c" },
  lodging: { label: "Stay", icon: BedDouble, color: "#0277b6" },
  other: { label: "Stop", icon: MapPin, color: "#6c6884" },
};
