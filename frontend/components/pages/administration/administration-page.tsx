"use client"

import { useState, useEffect } from "react"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { LLMProvidersTab } from "@/components/administration/llm-providers-tab"
// import { PromptsTab } from "@/components/administration/prompts-tab"

export default function AdministrationPage() {
  const [activeTab, setActiveTab] = useState("llm-providers")
  const [createProviderModalOpen, setCreateProviderModalOpen] = useState(false)

  // Listen for create provider button click from header
  useEffect(() => {
    const handleCreateProvider = () => {
      if (activeTab === "llm-providers") {
        setCreateProviderModalOpen(true)
      }
    }
    window.addEventListener("createProviderClick", handleCreateProvider)
    return () => window.removeEventListener("createProviderClick", handleCreateProvider)
  }, [activeTab])

  return (
    <main className="flex-1 bg-white p-6">
      <div className="w-full">
        <Tabs value={activeTab} onValueChange={setActiveTab} className="w-full">
          <TabsList className="mb-6 h-auto rounded-none border-b border-[rgba(28,51,84,0.08)] bg-transparent p-0">
            <TabsTrigger 
              value="llm-providers" 
              className="rounded-none border-b-2 border-transparent px-5 py-3 text-sm font-medium text-[rgba(8,31,64,0.55)] data-[state=active]:border-[#00ab7d] data-[state=active]:bg-transparent data-[state=active]:text-[#081F40]"
            >
              LLM Providers
            </TabsTrigger>
            {/* <TabsTrigger 
              value="prompts"
              className="px-6 py-3 text-sm font-medium text-gray-600 data-[state=active]:text-[#00ab7d] data-[state=active]:bg-transparent data-[state=active]:border-b-2 data-[state=active]:border-[#00ab7d] rounded-none"
            >
              Prompts
            </TabsTrigger> */}
          </TabsList>
          
          <TabsContent value="llm-providers" className="mt-0">
            <LLMProvidersTab 
              createModalOpen={createProviderModalOpen}
              onCloseCreateModal={() => setCreateProviderModalOpen(false)}
            />
          </TabsContent>
          
          {/* <TabsContent value="prompts" className="mt-0">
            <PromptsTab />
          </TabsContent> */}
        </Tabs>
      </div>
    </main>
  )
}
