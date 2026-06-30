import React from 'react';
// Intentionally importing Switch and useHistory which do not exist in react-router-dom v6
import { BrowserRouter as Router, Route, Switch, useHistory } from 'react-router-dom';

function Home() {
  const history = useHistory();
  
  const handleClick = () => {
    history.push('/about');
  };

  return (
    <div>
      <h1>Home Page</h1>
      <button onClick={handleClick}>Go to About</button>
    </div>
  );
}

function About() {
  return <h1>About Page</h1>;
}

export default function App() {
  return (
    <Router>
      <Switch>
        <Route exact path="/" component={Home} />
        <Route path="/about" component={About} />
      </Switch>
    </Router>
  );
}
