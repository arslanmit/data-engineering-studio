ThisBuild / scalaVersion := "3.9.0"
ThisBuild / organization := "studio.dataengineering"

name := "studio-scala-lab"
scalacOptions ++= Seq("-deprecation", "-feature", "-release:17")
libraryDependencies ++= Seq(
  "com.fasterxml.jackson.core" % "jackson-databind" % "2.22.1",
  "org.scalameta" %% "munit" % "1.3.6" % Test
)
