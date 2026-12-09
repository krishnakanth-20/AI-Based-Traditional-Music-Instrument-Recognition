import { Alert, Box, Button, CircularProgress, Typography } from '@mui/material'
import GraphicEqRounded from '@mui/icons-material/GraphicEqRounded'
import { Link } from 'react-router-dom'

export function Brand() {
  return <Link className="brand" to="/" aria-label="Raga Studio home">
    <span className="brand-mark"><GraphicEqRounded fontSize="small" /></span>
    <span>Raga<span className="brand-studio"> Studio</span></span>
  </Link>
}

export function PageHeading({ eyebrow, title, description, action }) {
  return <header className="page-heading">
    <div>
      {eyebrow && <span className="eyebrow">{eyebrow}</span>}
      <Typography variant="h1">{title}</Typography>
      {description && <p>{description}</p>}
    </div>
    {action}
  </header>
}

export function Pending({ message }) {
  return <Box className="pending" role="status"><CircularProgress size={18} /> {message}</Box>
}

export function Problem({ message, retry }) {
  return <Alert severity="error" action={retry && <Button color="inherit" size="small" onClick={retry}>Try again</Button>}>
    {message}
  </Alert>
}
