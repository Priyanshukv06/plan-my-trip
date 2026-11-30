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

export const CATEGORIES: Record<Stop["category"], { label: string; icon: LucideIcon }> = {
  sight: { label: "Sight", icon: Landmark },
  culture: { label: "Culture", icon: Palette },
  food: { label: "Food & drink", icon: UtensilsCrossed },
  nature: { label: "Outdoors", icon: Trees },
  activity: { label: "Activity", icon: Ticket },
  shopping: { label: "Shopping", icon: ShoppingBag },
  nightlife: { label: "Nightlife", icon: Wine },
  transport: { label: "Transport", icon: TrainFront },
  lodging: { label: "Stay", icon: BedDouble },
  other: { label: "Stop", icon: MapPin },
};
