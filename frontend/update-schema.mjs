import { readFileSync, writeFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'

const openapiPath = fileURLToPath(new URL('../docs/openapi.json', import.meta.url))
const target = fileURLToPath(new URL('./src/api/schema.ts', import.meta.url))
const EXCLUDED_PATHS = new Set(['/health', '/health/ready', '/api/v1/payments/sepay/webhook'])

const spec = JSON.parse(readFileSync(openapiPath, 'utf8'))

const key = (name) => (/^[A-Za-z_$][\w$]*$/.test(name) ? name : JSON.stringify(name))

function toType(schema) {
  if (!schema || Object.keys(schema).length === 0) return 'unknown'
  if (schema.$ref) return `Schemas[${JSON.stringify(schema.$ref.split('/').pop())}]`
  if (schema.anyOf) return schema.anyOf.map(toType).join(' | ')
  if (schema.oneOf) return schema.oneOf.map(toType).join(' | ')
  if (schema.allOf) return schema.allOf.map(toType).join(' & ')
  if (schema.enum) return schema.enum.map((value) => JSON.stringify(value)).join(' | ')
  if (schema.const !== undefined) return JSON.stringify(schema.const)
  switch (schema.type) {
    case 'string':
      return schema.format === 'binary' ? 'Blob' : 'string'
    case 'integer':
    case 'number':
      return 'number'
    case 'boolean':
      return 'boolean'
    case 'null':
      return 'null'
    case 'array':
      return `(${toType(schema.items)})[]`
    case 'object':
      return toObject(schema)
    default:
      return schema.properties ? toObject(schema) : 'unknown'
  }
}

function toObject(schema) {
  const required = new Set(schema.required ?? [])
  const fields = Object.entries(schema.properties ?? {}).map(
    ([name, value]) => `${key(name)}${required.has(name) ? '' : '?'}: ${toType(value)}`,
  )
  if (fields.length > 0) return `{ ${fields.join('; ')} }`
  const extra = schema.additionalProperties
  if (extra) return `Record<string, ${extra === true ? 'unknown' : toType(extra)}>`
  return 'Record<string, unknown>'
}

const schemas = Object.entries(spec.components?.schemas ?? {})
  .map(([name, s]) => `  ${key(name)}: ${toType(s)}`)
  .join('\n')

function renderParams(parameters = []) {
  const byIn = {}
  for (const p of parameters) {
    byIn[p.in] ??= []
    byIn[p.in].push(p)
  }
  const groups = []
  for (const [where, list] of Object.entries(byIn)) {
    const required = list.some((p) => p.required)
    const fields = list
      .map((p) => `${key(p.name)}${p.required ? '' : '?'}: ${toType(p.schema)}`)
      .join('; ')
    groups.push(`${where}${required ? '' : '?'}: { ${fields} }`)
  }
  return groups.join('; ')
}

function renderBody(content) {
  if (!content) return null
  const json = content['application/json']
  if (json) return `body: ${toType(json.schema)}`
  const form = content['multipart/form-data'] ?? content['application/x-www-form-urlencoded']
  if (form) return `body: ${toType(form.schema)} | FormData`
  return 'body: unknown'
}

function renderResponses(responses = {}) {
  const pairs = []
  for (const [code, r] of Object.entries(responses)) {
    if (code.startsWith('2')) {
      const content = r.content?.['application/json']
      const type = content ? toType(content.schema) : 'void'
      pairs.push(`${code}: ${type}`)
    }
  }
  return pairs.length > 0 ? pairs.join('; ') : '200: unknown'
}

const paths = Object.entries(spec.paths ?? {})
  .filter(([path]) => !EXCLUDED_PATHS.has(path))
  .map(([path, methods]) => {
    const methodEntries = Object.entries(methods)
      .filter(([m]) => ['get', 'post', 'put', 'patch', 'delete'].includes(m))
      .map(([method, op]) => {
        const parts = []
        const params = renderParams(op.parameters)
        if (params) parts.push(params)
        const body = renderBody(op.requestBody)
        if (body) parts.push(body)
        const req = parts.length > 0 ? `{ ${parts.join('; ')} }` : 'void'
        const res = `{ ${renderResponses(op.responses)} }`
        return `    ${method}: { req: ${req}; res: ${res} }`
      })
      .join('\n')
    return `  ${JSON.stringify(path)}: {\n${methodEntries}\n  }`
  })
  .join('\n')

const banner = `// AUTO-GENERATED from backend OpenAPI spec. DO NOT EDIT BY HAND.
// Run: node scripts/generate-api-types.mjs
/* eslint-disable */
// @ts-nocheck
`

const out = `${banner}
export interface Schemas {
${schemas}
}

export interface Paths {
${paths}
}
`

writeFileSync(target, out, 'utf8')
console.log(`Wrote ${target}`)
