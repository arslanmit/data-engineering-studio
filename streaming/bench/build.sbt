ThisBuild / scalaVersion := "2.13.16"

name := "studio-streaming-benchmark"

libraryDependencies ++= Seq(
  "org.apache.spark" %% "spark-sql" % "4.0.1",
  "org.apache.spark" %% "spark-sql-kafka-0-10" % "4.0.1"
)

Compile / run / fork := true
Compile / run / javaOptions ++= Seq(
  "-Xms512m",
  "-Xmx2g",
  "-Dspark.ui.enabled=false",
  "--add-opens=java.base/java.lang=ALL-UNNAMED",
  "--add-opens=java.base/java.lang.invoke=ALL-UNNAMED",
  "--add-opens=java.base/java.nio=ALL-UNNAMED",
  "--add-opens=java.base/java.util=ALL-UNNAMED",
  "--add-opens=java.base/sun.nio.ch=ALL-UNNAMED"
)

Compile / run / mainClass := Some("StreamingBench")
