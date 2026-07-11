import { combineReducers } from '@reduxjs/toolkit'
import authReducer from './features/auth/authSlice'
import titleReducer from './features/title/titleSlice'
// import userReducer from './features/user/userSlice'

export const rootReducer = combineReducers({
  auth: authReducer,
  title: titleReducer,
//   user: userReducer,
})
