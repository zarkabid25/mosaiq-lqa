"use client"

import { useState } from "react"
import { Button } from "./ui/button"
import { Input } from "./ui/input"
import { Card, CardContent } from "./ui/card"
import { Badge } from "./ui/badge"
import { Avatar, AvatarFallback } from "./ui/avatar"
import { Search, Filter, Plus, Bell, Menu } from "lucide-react"
import { AppSidebar } from "./app-sidebar"
import { ClientForm } from "./clients/client-form"
import { ClientsTable } from "./clients/clients-table"

interface Client {
  id: string
  name: string
  industry: string
  email: string
  projectsCount?: number
  status?: "active" | "inactive"
}

interface ClientsPageProps {
  onNavigate: (page: string) => void
}

export function ClientsPage({ onNavigate }: ClientsPageProps) {
  const [showClientForm, setShowClientForm] = useState(false)
  const [editingClient, setEditingClient] = useState<Client | null>(null)
  const [clients, setClients] = useState<Client[]>([
    {
      id: "1",
      name: "TechCorp Inc.",
      industry: "Technology",
      email: "contact@techcorp.com",
      projectsCount: 5,
      status: "active",
    },
    {
      id: "2",
      name: "GlobalApp Ltd.",
      industry: "Technology",
      email: "hello@globalapp.com",
      projectsCount: 3,
      status: "active",
    },
    {
      id: "3",
      name: "BrandX",
      industry: "Marketing",
      email: "info@brandx.com",
      projectsCount: 2,
      status: "active",
    },
    {
      id: "4",
      name: "SoftSolutions",
      industry: "Technology",
      email: "support@softsolutions.com",
      projectsCount: 1,
      status: "inactive",
    },
  ])

  const handleAddClient = (clientData: Client) => {
    if (editingClient) {
      setClients(clients.map((c) => (c.id === editingClient.id ? { ...clientData, id: editingClient.id } : c)))
      setEditingClient(null)
    } else {
      const newClient = {
        ...clientData,
        id: Date.now().toString(),
        projectsCount: 0,
        status: "active" as const,
      }
      setClients([newClient, ...clients])
    }
    setShowClientForm(false)
  }

  const handleEditClient = (client: Client) => {
    setEditingClient(client)
    setShowClientForm(true)
  }

  const handleDeleteClient = (clientId: string) => {
    setClients(clients.filter((c) => c.id !== clientId))
  }

  const activeClients = clients.filter((c) => c.status === "active").length
  const totalProjects = clients.reduce((sum, c) => sum + (c.projectsCount || 0), 0)

  return (
    <div className="flex h-screen bg-gray-50">
      {/* Sidebar */}
      <AppSidebar currentPage="clients" onNavigate={onNavigate} />

      {/* Main Content */}
      <div className="flex-1 flex flex-col">
        {/* Header */}
        <header className="bg-white border-b border-gray-200 px-4 py-2">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-3">
              <Menu className="w-4 h-4 text-gray-400" />
              <h1 className="text-lg font-semibold text-gray-900">Clients</h1>
            </div>
            <div className="flex items-center gap-3">
              <div className="relative">
                <Search className="w-3 h-3 absolute left-2 top-1/2 transform -translate-y-1/2 text-gray-400" />
                <Input placeholder="Search clients..." className="pl-7 h-8 w-64 text-sm" />
              </div>
              <Button variant="ghost" size="icon" className="h-8 w-8">
                <Bell className="w-4 h-4" />
              </Button>
              <Avatar className="h-7 w-7">
                <AvatarFallback className="bg-[#35b083] text-white text-xs">M</AvatarFallback>
              </Avatar>
            </div>
          </div>
        </header>

        {/* Content */}
        <main className="flex-1 p-3">
          {/* Controls */}
          <div className="flex items-center justify-between mb-3">
            <div className="flex items-center gap-2">
              <div className="flex items-center gap-1">
                <span className="text-sm text-gray-600">All Clients</span>
                <Badge variant="secondary" className="bg-gray-100 text-xs h-4 px-2 rounded-md">
                  {clients.length}
                </Badge>
              </div>
              <Button variant="outline" size="sm" className="h-6 text-xs bg-transparent rounded-md">
                <Filter className="w-3 h-3 mr-1" />
                Filter
              </Button>
            </div>
            <Button
              className="bg-[#35b083] hover:bg-[#2d9970] h-6 text-xs rounded-md"
              onClick={() => setShowClientForm(true)}
            >
              <Plus className="w-3 h-3 mr-1" />
              Add Client
            </Button>
          </div>

          {/* Stats Cards */}
          <div className="grid grid-cols-3 gap-3 mb-4">
            <Card className="p-2 rounded-lg">
              <CardContent className="p-0">
                <div className="text-xs text-gray-600 mb-1">Total Clients</div>
                <div className="text-lg font-bold text-gray-900">{clients.length}</div>
              </CardContent>
            </Card>
            <Card className="p-2 rounded-lg">
              <CardContent className="p-0">
                <div className="text-xs text-gray-600 mb-1">Active Clients</div>
                <div className="text-lg font-bold text-gray-900">{activeClients}</div>
              </CardContent>
            </Card>
            <Card className="p-2 rounded-lg">
              <CardContent className="p-0">
                <div className="text-xs text-gray-600 mb-1">Total Projects</div>
                <div className="text-lg font-bold text-gray-900">{totalProjects}</div>
              </CardContent>
            </Card>
          </div>

          {/* Clients Table */}
          <ClientsTable clients={clients} onEdit={handleEditClient} onDelete={handleDeleteClient} />
        </main>
      </div>

      {/* Client Form Modal */}
      <ClientForm
        isOpen={showClientForm}
        onClose={() => {
          setShowClientForm(false)
          setEditingClient(null)
        }}
        onSubmit={handleAddClient}
        client={editingClient}
      />
    </div>
  )
}
