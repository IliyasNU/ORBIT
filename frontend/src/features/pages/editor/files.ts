import { insertOrUpdateBlockForSlashMenu } from '@blocknote/core'
import type { AnyEditor } from './scope'

const PICTURES = /^image\/(png|jpeg|gif|webp)$/

/** Shows each file at once as a line that is loading, then puts the uploaded file in its place. */
export async function insertFiles(editor: AnyEditor, files: File[]) {
  let last: string | null = null
  for (const file of files) {
    const block = { type: PICTURES.test(file.type) ? 'image' : 'file', props: { name: file.name } }
    const inserted: { id: string } | undefined = last ? editor.insertBlocks([block], last, 'after')[0] : insertOrUpdateBlockForSlashMenu(editor, block)
    if (!inserted) continue
    last = inserted.id
    await fill(editor, last, file)
  }
}

/** Uploads a file into an existing block; a block that stays empty after a failure is removed. */
export async function fill(editor: AnyEditor, id: string, file: File) {
  try {
    const update = await editor.uploadFile!(file, id)
    if (editor.getBlock(id)) editor.updateBlock(id, update as object)
  } catch {
    const block = editor.getBlock(id)
    if (block && !block.props.url) editor.removeBlocks([id])
  }
}

/** Opens the file dialog of the system directly: one step instead of a panel with a button. */
export function pickFiles(kind: 'image' | 'file', done: (files: File[]) => void) {
  const input = document.createElement('input')
  input.type = 'file'
  input.multiple = true
  if (kind === 'image') input.accept = 'image/png,image/jpeg,image/gif,image/webp'
  input.onchange = () => { if (input.files?.length) done([...input.files]) }
  input.click()
}
