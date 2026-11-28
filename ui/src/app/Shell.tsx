import { useState } from "react";
import { Outlet } from "react-router-dom";
import { CommandPalette } from "./CommandPalette";
import { NavRail } from "./NavRail";
import { TopBar } from "./TopBar";

export function Shell() {
  const [paletteOpen, setPaletteOpen] = useState(false);
  return (
    <div data-testid="shell-root" className="flex h-full min-h-0 flex-col bg-bg">
      <TopBar onOpenPalette={() => setPaletteOpen(true)} />
      <div data-testid="shell-body" className="flex min-h-0 flex-1">
        <NavRail />
        <main className="flex min-w-0 flex-1 flex-col">
          <Outlet />
        </main>
      </div>
      <CommandPalette open={paletteOpen} onOpenChange={setPaletteOpen} />
    </div>
  );
}
