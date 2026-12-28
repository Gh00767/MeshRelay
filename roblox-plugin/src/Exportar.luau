-- Studio -> Blender: lê a seleção, envia geometria e texturas acessíveis e grava as marcas que o Blender devolve.
-- Nada é publicado na conta. O que o Studio não deixa ler vira caixa aproximada e nunca substitui o original.
local AS = game:GetService("AssetService")
local Http = game:GetService("HttpService")
local CS = game:GetService("CollectionService")
local Codigo = game:GetService("EncodingService")
local E = {}
local PEDACO = 800000

local function cfl(c) return { c:GetComponents() } end
local function id() return (Http:GenerateGUID(false):gsub("-", ""):lower()) end
local function temPartes(i) return i:FindFirstChildWhichIsA("BasePart", true) ~= nil end

-- ---------- geometria das peças nativas (nos eixos da própria peça, ocupando exatamente Size) ----------
local function novaGeo() return { v = {}, f = {}, n = {}, fn = {} } end
local function ar(x) return math.round(x * 10000) / 10000 end -- menos bytes na transferência
local function tri(g, a, b, c, na, nb, nc)
	for _, q in { { a, na }, { b, nb or na }, { c, nc or na } } do
		local v, n = q[1], q[2]
		local k = #g.v // 3
		table.insert(g.v, ar(v.X)) table.insert(g.v, ar(v.Y)) table.insert(g.v, ar(v.Z))
		table.insert(g.n, ar(n.X)) table.insert(g.n, ar(n.Y)) table.insert(g.n, ar(n.Z))
		table.insert(g.f, k) table.insert(g.fn, k)
	end
end
-- vértices iguais viram um só (o Blender calcula as arestas vivas pelas normais)
local function soldar(g)
	local mapa, v, novo = {}, {}, {}
	for i = 1, #g.v, 3 do
		local k = ("%.4f %.4f %.4f"):format(g.v[i], g.v[i + 1], g.v[i + 2])
		if not mapa[k] then mapa[k] = #v // 3 table.insert(v, g.v[i]) table.insert(v, g.v[i + 1]) table.insert(v, g.v[i + 2]) end
		novo[(i - 1) // 3] = mapa[k]
	end
	for i, q in g.f do g.f[i] = novo[q] end
	g.v = v
	return g
end
local function poligono(g, pontos)
	local n = (pontos[2] - pontos[1]):Cross(pontos[3] - pontos[1]).Unit
	for i = 2, #pontos - 1 do tri(g, pontos[1], pontos[i], pontos[i + 1], n) end
end
local function convexo(s, faces)
	local g = novaGeo()
	for _, f in faces do
		local p = {}
		for i, q in f do p[i] = Vector3.new(q[1], q[2], q[3]) * s / 2 end
		poligono(g, p)
	end
	return soldar(g)
end
local CAIXA = {
	{ {1,-1,-1}, {1,1,-1}, {1,1,1}, {1,-1,1} }, { {-1,-1,1}, {-1,1,1}, {-1,1,-1}, {-1,-1,-1} },
	{ {-1,1,-1}, {-1,1,1}, {1,1,1}, {1,1,-1} }, { {-1,-1,1}, {-1,-1,-1}, {1,-1,-1}, {1,-1,1} },
	{ {1,-1,1}, {1,1,1}, {-1,1,1}, {-1,-1,1} }, { {-1,-1,-1}, {-1,1,-1}, {1,1,-1}, {1,-1,-1} },
}
local CUNHA = {
	{ {-1,-1,-1}, {1,-1,-1}, {1,-1,1}, {-1,-1,1} }, { {1,-1,1}, {1,1,1}, {-1,1,1}, {-1,-1,1} },
	{ {-1,-1,-1}, {-1,1,1}, {1,1,1}, {1,-1,-1} }, { {1,-1,-1}, {1,1,1}, {1,-1,1} }, { {-1,-1,1}, {-1,1,1}, {-1,-1,-1} },
}
local CANTO = {
	{ {-1,-1,-1}, {1,-1,-1}, {1,-1,1}, {-1,-1,1} }, { {1,-1,-1}, {1,1,-1}, {1,-1,1} }, { {1,-1,-1}, {-1,-1,-1}, {1,1,-1} },
	{ {1,-1,1}, {1,1,-1}, {-1,-1,1} }, { {-1,-1,1}, {1,1,-1}, {-1,-1,-1} },
}
local function esfera(s)
	local g, r = novaGeo(), math.min(s.X, s.Y, s.Z) / 2
	local function p(i, j)
		local a, b = math.pi * i / 16, 2 * math.pi * j / 24
		return Vector3.new(math.sin(a) * math.cos(b), math.cos(a), math.sin(a) * math.sin(b))
	end
	for i = 0, 15 do
		for j = 0, 23 do
			local a, b, c, d = p(i, j), p(i + 1, j), p(i + 1, j + 1), p(i, j + 1)
			if i < 15 then tri(g, a * r, c * r, b * r, a, c, b) end
			if i > 0 then tri(g, a * r, d * r, c * r, a, d, c) end
		end
	end
	return soldar(g)
end
local function cilindro(s) -- o eixo do cilindro do Roblox é o X
	local g, r, x = novaGeo(), math.min(s.Y, s.Z) / 2, s.X / 2
	local function p(j) local b = 2 * math.pi * j / 24 return Vector3.new(0, math.cos(b), math.sin(b)) end
	for j = 0, 23 do
		local a, b = p(j), p(j + 1)
		local e, d = Vector3.new(-x, 0, 0), Vector3.new(x, 0, 0)
		tri(g, e + a * r, d + a * r, d + b * r, a, a, b)
		tri(g, e + a * r, d + b * r, e + b * r, a, b, b)
		tri(g, d, d + b * r, d + a * r, Vector3.xAxis)
		tri(g, e, e + a * r, e + b * r, -Vector3.xAxis)
	end
	return soldar(g)
end

local function geoMalha(p)
	local m = AS:CreateEditableMeshAsync(p.MeshContent)
	local g = novaGeo()
	g.u, g.fu = {}, {}
	local base = p.MeshSize
	local k = Vector3.new(p.Size.X / math.max(base.X, 1e-4), p.Size.Y / math.max(base.Y, 1e-4), p.Size.Z / math.max(base.Z, 1e-4))
	local iv, mn, mx = {}, Vector3.one * math.huge, Vector3.one * -math.huge
	for n, v in m:GetVertices() do
		local q = m:GetPosition(v)
		mn, mx = mn:Min(q), mx:Max(q)
		iv[v] = n - 1
	end
	local meio = (mn + mx) / 2
	for _, v in m:GetVertices() do
		local q = (m:GetPosition(v) - meio) * k
		table.insert(g.v, ar(q.X)) table.insert(g.v, ar(q.Y)) table.insert(g.v, ar(q.Z))
	end
	local nn, nu = {}, {}
	for t, face in m:GetFaces() do
		local vs, ns, us = m:GetFaceVertices(face), m:GetFaceNormals(face), m:GetFaceUVs(face)
		for c = 1, 3 do
			table.insert(g.f, iv[vs[c]])
			local nid = ns[c]
			if not nn[nid] then
				nn[nid] = #g.n // 3
				local q = (m:GetNormal(nid) / k).Unit
				table.insert(g.n, ar(q.X)) table.insert(g.n, ar(q.Y)) table.insert(g.n, ar(q.Z))
			end
			table.insert(g.fn, nn[nid])
			local uid = us[c]
			if uid and not nu[uid] then
				nu[uid] = #g.u // 2
				local q = m:GetUV(uid)
				table.insert(g.u, ar(q.X)) table.insert(g.u, ar(q.Y))
			end
			table.insert(g.fu, uid and nu[uid] or 0)
		end
		if t % 3000 == 0 then task.wait() end
	end
	m:Destroy()
	if #g.u == 0 then g.u, g.fu = nil, nil end
	return g
end

-- devolve geometria, aproximada?
function E.geometria(p, aviso)
	if p:IsA("MeshPart") then
		local ok, g = pcall(geoMalha, p)
		if ok then return g, false end
		aviso(p.Name .. ": o Studio não deixa ler esta malha (asset de outra conta ou sem permissão); vai uma caixa no lugar")
		return convexo(p.Size, CAIXA), true
	end
	if p:IsA("WedgePart") then return convexo(p.Size, CUNHA), false end
	if p:IsA("CornerWedgePart") then return convexo(p.Size, CANTO), false end
	if p:IsA("Part") then
		if p.Shape == Enum.PartType.Ball then return esfera(p.Size), false end
		if p.Shape == Enum.PartType.Cylinder then return cilindro(p.Size), false end
		if p.Shape == Enum.PartType.Wedge then return convexo(p.Size, CUNHA), false end
		if p.Shape == Enum.PartType.CornerWedge then return convexo(p.Size, CANTO), false end
		return convexo(p.Size, CAIXA), false
	end
	aviso(p.Name .. ": " .. p.ClassName .. " não pode ser lida pela API do Roblox; vai uma caixa no lugar e o original fica intacto")
	return convexo(p.Size, CAIXA), true
end

-- ---------- árvore ----------
function E.coletar(selecao, escala)
	local dados = { formato = 1, escala = escala or 1, raizes = {}, geos = {}, imagens = {}, avisos = {} }
	local textos, instancias, imagens, total = {}, {}, {}, 0
	local function aviso(t) if #dados.avisos < 30 then table.insert(dados.avisos, t) end end
	local function guardar(prefixo, texto)
		total += 1
		local k = prefixo .. total
		textos[k] = texto
		return k
	end
	local function imagem(conteudo, nome)
		if conteudo.SourceType == Enum.ContentSourceType.None then return nil end
		local chave = conteudo.Uri or tostring(conteudo.Object)
		if imagens[chave] == nil then
			local ok, r = pcall(function()
				local im = AS:CreateEditableImageAsync(conteudo)
				local s = im.Size
				local b = im:ReadPixelsBuffer(Vector2.zero, s)
				local k = guardar("i", buffer.tostring(Codigo:Base64Encode(b)))
				dados.imagens[k] = { w = s.X, h = s.Y }
				im:Destroy()
				return k
			end)
			imagens[chave] = ok and r or false
			if not ok then aviso(nome .. ": textura não pôde ser lida (sem permissão ou asset de outra conta)") end
		end
		return imagens[chave] or nil
	end
	local function peca(p)
		local g, aprox = E.geometria(p, aviso)
		local k = guardar("g", Http:JSONEncode(g))
		table.insert(dados.geos, k)
		local c = p.Color
		local r = { geo = k, cor = { math.round(c.R * 255), math.round(c.G * 255), math.round(c.B * 255) }, material = p.Material.Name,
			transp = p.Transparency, refl = p.Reflectance, mapas = {}, fixa = aprox or nil }
		local sa = p:FindFirstChildWhichIsA("SurfaceAppearance")
		if sa then
			r.mapas.cor = imagem(sa.ColorMapContent, p.Name)
			r.mapas.normal = imagem(sa.NormalMapContent, p.Name)
			r.mapas.rug = imagem(sa.RoughnessMapContent, p.Name)
			r.mapas.metal = imagem(sa.MetalnessMapContent, p.Name)
		elseif p:IsA("MeshPart") then r.mapas.cor = imagem(p.TextureContent, p.Name) end
		return r
	end
	local function uidDe(i)
		local u = i:GetAttribute("BB_Id")
		if type(u) ~= "string" or #u ~= 32 or instancias[u] then u = id() end
		instancias[u] = i
		return u
	end
	local function quadro(i)
		if i:IsA("Model") then return i:GetPivot() end
		if not i:IsA("BasePart") then return nil end
		return i.CFrame * CFrame.new(-(i:GetAttribute("BB_Centro") or Vector3.zero))
	end
	local function no(i, base)
		local q = quadro(i) or base or CFrame.identity
		local n = { uid = uidDe(i), nome = i.Name, cf = cfl(base and base:ToObjectSpace(q) or q), pecas = {}, filhos = {} }
		if i:IsA("BasePart") then table.insert(n.pecas, peca(i)) end
		for _, f in i:GetChildren() do
			if f:IsA("BasePart") and i:IsA("Model") and f:GetAttribute("BB_Chave") and not f:GetAttribute("BB_Id") then
				table.insert(n.pecas, peca(f)) -- peça de um modelo que veio do Blender: fica no mesmo objeto
				if temPartes(f) then aviso(f.Name .. ": os filhos desta peça não foram enviados") end
			elseif f:IsA("BasePart") or ((f:IsA("Model") or f:IsA("Folder")) and temPartes(f)) then
				table.insert(n.filhos, no(f, q))
			end
		end
		return n
	end
	local escolhidas = {}
	for _, s in selecao do
		if (s:IsA("BasePart") or ((s:IsA("Model") or s:IsA("Folder")) and temPartes(s))) and not s:IsA("Terrain") then
			local dentro = false
			for _, o in selecao do if o ~= s and s:IsDescendantOf(o) then dentro = true end end
			if not dentro then table.insert(escolhidas, s) end
		end
	end
	assert(#escolhidas > 0, "Selecione no Studio um Model ou peça para enviar")
	for _, s in escolhidas do table.insert(dados.raizes, no(s)) end
	textos.lote = Http:JSONEncode(dados)
	return textos, instancias, dados
end

-- ---------- marcas que ligam a instância ao objeto do Blender ----------
function E.marcar(instancias, marcas, dono, escala)
	for uid, m in marcas do
		local i = instancias[uid]
		if not i or i:IsA("Folder") then continue end
		local function peca(p, chave, d)
			if p:GetAttribute("BB_Malha") then return end
			p:SetAttribute("BB_Chave", chave)
			p:SetAttribute("BB_Malha", d.malha)
			p:SetAttribute("BB_Mat", d.mat)
			p:SetAttribute("BB_Centro", Vector3.new(unpack(d.centro)))
			p:SetAttribute("BB_Tam", Vector3.new(unpack(d.tam)))
			p:SetAttribute("BB_Cor", Color3.fromRGB(unpack(d.cor)))
			p:SetAttribute("BB_Transp", p.Transparency)
			p:SetAttribute("BB_Refl", p.Reflectance)
			p:SetAttribute("BB_Material", p.Material.Name)
			p:SetAttribute("BB_Nativo", true)
		end
		if i:IsA("BasePart") then
			for chave, d in m.pecas do peca(i, chave, d) break end
		else
			local livres = {}
			for _, p in i:GetChildren() do
				if p:IsA("BasePart") and p:GetAttribute("BB_Chave") and not p:GetAttribute("BB_Id") then livres[p:GetAttribute("BB_Chave")] = p end
			end
			for chave, d in m.pecas do if livres[chave] then peca(livres[chave], chave, d) end end
		end
		i:SetAttribute("BB_Id", uid)
		i:SetAttribute("BB_Nome", i.Name)
		i:SetAttribute("BB_Rel", CFrame.new(unpack(m.cf)))
		i:SetAttribute("BB_Dono", dono)
		i:SetAttribute("BB_Origem", "studio")
		if not CS:HasTag(i, "BlenderBridge") then CS:AddTag(i, "BlenderBridge") end
	end
end

-- ---------- envio ----------
function E.enviar(N, op, sessao, textos, cancelado, avisar)
	local ordem, total, feito = {}, 0, 0
	for k, t in textos do table.insert(ordem, k) total += (#t + PEDACO - 1) // PEDACO end
	local function post(h, i, corpo)
		local r = Http:RequestAsync({ Url = ("%s/receber?op=%s&sessao=%s&h=%s&i=%d"):format(N.URL, op, sessao, h, i), Method = "POST",
			Headers = { ["X-Blender-Bridge"] = "2", ["X-MeshRelay"] = "2", ["Content-Type"] = "text/plain" }, Body = corpo })
		assert(r.Success, "o Blender recusou a transferência (" .. r.StatusCode .. ")")
	end
	for _, k in ordem do
		local t = textos[k]
		for i = 1, (#t + PEDACO - 1) // PEDACO do
			assert(not cancelado(), "cancelado")
			post(k, i, t:sub((i - 1) * PEDACO + 1, i * PEDACO))
			feito += 1
			avisar("Enviando para o Blender", feito, total)
		end
	end
	post("fim", 1, "1")
end

return E
