"use client";

import { useState, useEffect, useRef } from "react";

interface Client {
  id: number;
  display_name: string;
  user_info?: {
    display_name: string;
  };
}

interface Props {
  clients: Client[];
  selectedClientId: number | undefined;
  setSelectedClientId: (id: number | undefined) => void;
  setPage: (page: number) => void;
}

export function SearchableDropdown({
  clients,
  selectedClientId,
  setSelectedClientId,
  setPage,
}: Props) {
  const [query, setQuery] = useState("");
  const [open, setOpen] = useState(false);
  const containerRef = useRef<HTMLDivElement>(null);

  // Find the selected client name
  const selectedClient = selectedClientId
    ? clients.find((c) => c.id === selectedClientId)
    : undefined;
  const selectedLabel = selectedClient
    ? selectedClient.name || `Client #${selectedClient.id}`
    : "All Clients";

  const filteredClients = clients.filter((client) => {
    const name = client.name || "";
    return name.toLowerCase().includes(query.toLowerCase());
  });

  const handleSelect = (id?: number) => {
    setSelectedClientId(id);
    setPage(1);
    setOpen(false);
  };

  // Close dropdown on outside click
  useEffect(() => {
    function handleClickOutside(event: MouseEvent) {
      if (containerRef.current && !containerRef.current.contains(event.target as Node)) {
        setOpen(false);
      }
    }
    document.addEventListener("mousedown", handleClickOutside);
    return () => document.removeEventListener("mousedown", handleClickOutside);
  }, []);

  return (
    <div className="relative w-52" ref={containerRef}>
      {/* Input with arrow */}
      <div className="relative">
        <input
          type="text"
          placeholder="Select Client"
          className="border border-gray-300 rounded px-2 py-1 text-sm w-full focus:outline-none focus:ring-2 focus:ring-[#00A875] hover:border-gray-400 hover:cursor-pointer pr-8"
          value={open ? query : selectedLabel}
          onChange={(e) => setQuery(e.target.value)}
          onFocus={() => {
            setOpen(true);
            setQuery("");
          }}
          readOnly={!open}
        />
        <span className="pointer-events-none absolute right-2 top-1/2 -translate-y-1/2 text-gray-400">
          <svg width="16" height="16" fill="none" viewBox="0 0 20 20"><path d="M6 8l4 4 4-4" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round"/></svg>
        </span>
      </div>

      {/* Dropdown list */}
      {open && (
        <div className="absolute z-10 w-full mt-1 bg-white border border-gray-200 rounded shadow max-h-60 overflow-y-auto">
          <div
            className={`px-3 py-2 text-sm hover:bg-gray-100 cursor-pointer ${selectedClientId === undefined ? 'bg-[#00A875]/10 font-semibold' : ''}`}
            onClick={() => handleSelect(undefined)}
          >
            All Clients
          </div>
          {filteredClients.length === 0 ? (
            <div className="px-3 py-2 text-sm text-gray-400">No results</div>
          ) : (
            filteredClients.map((client) => {
              const name = client.name || `Client #${client.id}`;
              return (
                <div
                  key={client.id}
                  className={`px-3 py-2 text-sm hover:bg-gray-100 cursor-pointer ${selectedClientId === client.id ? 'bg-[#00A875]/10 font-semibold' : ''}`}
                  onClick={() => handleSelect(client.id)}
                >
                  {name}
                </div>
              );
            })
          )}
        </div>
      )}
    </div>
  );
}
