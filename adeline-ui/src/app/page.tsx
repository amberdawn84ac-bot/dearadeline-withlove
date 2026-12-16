import Link from 'next/link';
import styles from './sites-home.module.css';

const LANDING_ART = '/landing-illustration.webp';
const ADELINE_FACE = '/adeline-face.webp';

const features = [
  ['♡', 'Student-Led Learning', 'Your student tells Adeline what they’re interested in. Curiosity becomes meaningful curriculum.'],
  ['◎', 'Skills & Credits Tracking', 'Save work as you go. Review what it demonstrates, and track credits once the requirements are met.'],
  ['⌁', 'Graduation Tracker', 'See what is complete, what is growing, and what still needs attention.'],
  ['▤', 'Portfolio Builder', 'Projects, lessons, and achievements become a beautiful record of real learning.'],
  ['◌', 'Gap Detection', 'Adeline notices missing foundations and gently works them into meaningful projects.'],
  ['✦', 'Learning Missions', 'Real investigations, creations, and challenges make education feel alive.'],
];

export default function Home() {
  return (
    <main className={styles.page}>
      <header className={styles.header}>
        <Link href="/" className={styles.brand}>Dear Adeline</Link>
        <nav aria-label="Account">
          <Link href="/login?parent=1">Parent sign-in</Link>
          <Link href="/login">Learner sign-in</Link>
        </nav>
      </header>

      <section className={styles.cover} aria-labelledby="home-title">
        <div className={styles.coverCopy}>
          <p className={styles.eyebrow}>Hands-on homeschool learning</p>
          <h1 id="home-title">Education as Unique as Your Child</h1>
          <p>Turn what your kids love into real homeschool projects, and see the skills and credits they earn along the way.</p>
          <div className={styles.actions}>
            <Link href="/login?parent=1&mode=register" className={styles.startButton}>Create a family account</Link>
            <Link href="/sample-lesson" className={styles.secondaryButton}>See a sample lesson</Link>
          </div>
        </div>
        <img className={styles.coverArt} src={LANDING_ART} alt="Adeline and a young learner exploring together on the pages of a storybook" />
      </section>

      <section className={styles.conversationSection} id="della">
        <div className={styles.conversationIntro}>
          <p>Learning starts with a conversation</p>
          <h2>Adeline listens before she teaches.</h2>
          <span>
            She begins with what your child already loves and turns it into
            projects, skills, and progress toward graduation.
          </span>
        </div>

        <div className={styles.chatExample}>
          <div className={styles.chatHeading}>
            <img src={ADELINE_FACE} alt="Adeline" />
            <div>
              <small>SAMPLE LEARNING CONVERSATION</small>
              <strong>Adeline</strong>
            </div>
            <i aria-hidden="true" />
          </div>
          <div className={styles.messages}>
            <p className={styles.adelineMessage}>Hi Della! What are you excited to learn about today? ☀️</p>
            <p className={styles.dellaMessage}>I want to grow my crochet business!</p>
            <p className={styles.adelineMessage}>Let’s price the yarn, calculate what you’d earn on each sale, and write a listing for one of your pieces.</p>
          </div>
          <p className={styles.chatPayoff}>One project, three skills: budgeting, calculating profit, and writing for a customer.</p>
        </div>
      </section>

      <section className={styles.features} id="features">
        <p>Why Dear Adeline?</p>
        <h2>Learning That Grows With You</h2>
        <span>Personal enough to follow their wonder. Structured enough to help them graduate.</span>
        <div className={styles.featureGrid}>
          {features.map(([icon, title, description]) => (
            <article key={title}>
              <b>{icon}</b>
              <h3>{title}</h3>
              <p>{description}</p>
            </article>
          ))}
        </div>
      </section>
      <section className={styles.family} aria-labelledby="family-title">
        <h2 id="family-title">Is Dear Adeline right for us?</h2>
        <p>Work on a project together. Each child gets their own learning record for what they show they can do.</p>
        <dl>
          <div><dt>Learning level</dt><dd>Learner setup offers kindergarten through grade 12, or a placement option if you’re not sure where to begin. Learners under 13 need parent approval before learning access opens.</dd></div>
          <div><dt>What parents do</dt><dd>Add or connect learners, choose projects to do together, and check each learner’s progress. Daily Bread offers a family Bible study.</dd></div>
          <div><dt>Plans and pricing</dt><dd><Link href="/pricing">Compare plans and what they include</Link> before choosing a subscription.</dd></div>
          <div><dt>Student privacy</dt><dd>Read the <Link href="/privacy">Children’s Privacy Notice</Link> to see what is collected and how parental approval works.</dd></div>
        </dl>
      </section>
    </main>
  );
}
